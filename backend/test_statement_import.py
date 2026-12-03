import io
import os
import unittest

from openpyxl import Workbook

import testing_env  # must come before `app`: switches to a throwaway test database
from app import app, db
from flask_jwt_extended import create_access_token
from models import Category, CategoryRule, StatementImport, Transaction, User


def make_statement():
    """An HDFC-style statement: rows every rule (not the AI model) can categorize."""
    wb = Workbook()
    ws = wb.active
    ws.append(['Date', 'Narration', 'Chq./Ref.No.', 'Value Dt', 'Withdrawal Amt.', 'Deposit Amt.', 'Closing Balance'])
    ws.append(['01/06/26', 'UPI-SWIGGY-swiggy@icici-ICIC0DC0099-412345678901-Payment', '', None, 450.0, None, 9550.0])
    ws.append(['02/06/26', 'UPI-ZEPTO MARKETPLACE-zeptomarketplace@ybl-YESB0YBLUPI-41234', '', None, 1234.5, None, 8315.5])
    ws.append(['03/06/26', 'NEFT CR-HDFC0001234-ACME TECH PVT LTD-SALARY JUNE', '', None, None, 50000.0, 58315.5])
    ws.append(['04/06/26', 'UPI-RAHUL SHARMA-9876543210@ybl-SBIN0001234-41234-Dinner', '', None, 600.0, None, 57715.5])
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer


class StatementImportTestCase(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True)
        testing_env.assert_test_database(app)
        self.client = app.test_client()
        with app.app_context():
            db.drop_all()
            db.create_all()
            user = User(email='import@example.com')
            user.set_password('password123')
            db.session.add(user)
            db.session.commit()
            self.user_id = user.id
            self.headers = {'Authorization': f'Bearer {create_access_token(identity=str(user.id))}'}

    def tearDown(self):
        with app.app_context():
            db.session.remove()
            db.drop_all()
            db.engine.dispose()  # close connections before deleting the file
        if os.path.exists(testing_env.TEST_DB_PATH):
            os.remove(testing_env.TEST_DB_PATH)

    def preview(self):
        response = self.client.post('/api/v1/transactions/preview', headers=self.headers,
                                    data={'files': (make_statement(), 'hdfc.xlsx')},
                                    content_type='multipart/form-data')
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()

    def test_preview_categorizes_without_saving(self):
        data = self.preview()
        rows = {r['merchant']: r for r in data['transactions']}
        self.assertEqual(rows['Swiggy']['category'], 'Food & Dining')
        self.assertEqual(rows['Zepto Marketplace']['category'], 'Groceries')
        self.assertEqual(rows['Rahul Sharma']['category'], 'To a Person')
        salary = next(r for r in data['transactions'] if r['type'] == 'income')
        self.assertEqual(salary['category'], 'Income')
        with app.app_context():
            self.assertEqual(Transaction.query.count(), 0)

    def test_guest_can_preview_and_download_report_without_login(self):
        response = self.client.post('/api/v1/transactions/preview',
                                    data={'files': (make_statement(), 'hdfc.xlsx')},
                                    content_type='multipart/form-data')
        self.assertEqual(response.status_code, 200, response.get_json())
        data = response.get_json()
        self.assertEqual(len(data['transactions']), 4)
        self.assertIn('Food & Dining', data['categories'])
        report = self.client.post('/api/v1/report', json={'transactions': data['transactions'],
                                                          'files': ['hdfc.xlsx']})
        self.assertEqual(report.status_code, 200)
        self.assertTrue(report.data.startswith(b'PK'))
        self.assertIn('2026-06-01_to_2026-06-04', report.headers['Content-Disposition'])
        # Saving still requires an account.
        save = self.client.post('/api/v1/transactions/confirm', json={'transactions': data['transactions']})
        self.assertEqual(save.status_code, 401)
        with app.app_context():
            self.assertEqual(Transaction.query.count(), 0)

    def test_manual_expenses_in_the_period_are_part_of_the_analysis(self):
        rows = self.preview()['transactions']
        import_id = self.client.post('/api/v1/transactions/confirm', headers=self.headers,
                                     json={'transactions': rows}).get_json()['import_id']
        categories = {c['name']: c['id'] for c in
                      self.client.get('/api/v1/categories', headers=self.headers).get_json()['categories']}
        add = lambda desc, amount, date: self.client.post('/api/v1/expenses', headers=self.headers, json={
            'description': desc, 'amount': amount, 'date': date, 'category_id': categories['Food & Dining']})
        add('birthday dinner', 1000, '2026-06-02')     # inside 1-4 Jun
        add('cinema', 500, '2026-07-15')               # outside

        detail = self.client.get(f'/api/v1/imports/{import_id}', headers=self.headers).get_json()
        self.assertEqual(detail['spent'], 2284.5 + 1000)
        self.assertEqual(detail['manual_count'], 1)
        manual = [t for t in detail['transactions'] if t['manual']]
        self.assertEqual([t['description'] for t in manual], ['birthday dinner'])
        food = next(c for c in detail['by_category'] if c['name'] == 'Food & Dining')
        self.assertEqual(food['amount'], 450 + 1000)
        listed = self.client.get('/api/v1/imports', headers=self.headers).get_json()['imports'][0]
        self.assertEqual(listed['spent'], 3284.5)

        # Deleting the upload removes its statement rows but keeps your manual expenses.
        deleted = self.client.delete(f'/api/v1/imports/{import_id}', headers=self.headers).get_json()
        self.assertEqual(deleted['deleted_transactions'], 4)
        with app.app_context():
            self.assertEqual(Transaction.query.count(), 2)

    def test_unlock_pdf_returns_an_unlocked_copy(self):
        from pypdf import PdfReader, PdfWriter
        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        writer.encrypt('secret123')
        locked = io.BytesIO()
        writer.write(locked)
        post = lambda pw: self.client.post('/api/v1/unlock-pdf', content_type='multipart/form-data',
                                           data={'file': (io.BytesIO(locked.getvalue()), 'statement.pdf'),
                                                 'password': pw})
        self.assertEqual(post('').status_code, 400)
        wrong = post('nope')
        self.assertEqual(wrong.status_code, 400)
        self.assertIn('Incorrect', wrong.get_json()['message'])
        ok = post('secret123')
        self.assertEqual(ok.status_code, 200)
        self.assertIn('statement_unlocked.pdf', ok.headers['Content-Disposition'])
        self.assertFalse(PdfReader(io.BytesIO(ok.data)).is_encrypted)

    def test_changing_a_saved_transaction_is_remembered(self):
        rows = self.preview()['transactions']
        self.client.post('/api/v1/transactions/confirm', headers=self.headers, json={'transactions': rows})
        with app.app_context():
            zepto = Transaction.query.filter(Transaction.description.like('%ZEPTO%')).first()
            shopping = Category.query.filter_by(user_id=self.user_id, name='Shopping').first()
            zepto_id, shopping_id = zepto.id, shopping.id
        changed = self.client.put(f'/api/v1/expenses/{zepto_id}', headers=self.headers,
                                  json={'category_id': shopping_id}).get_json()
        self.assertEqual(changed['rule_learned'], 'ZEPTOMARKETPLACE@YBL')
        again = {r['merchant']: r for r in self.preview()['transactions']}
        self.assertEqual(again['Zepto Marketplace']['category'], 'Shopping')
        self.assertEqual(again['Zepto Marketplace']['source'], 'your_rule')

    def test_custom_category_can_be_chosen_and_is_learned(self):
        self.client.post('/api/v1/categories', headers=self.headers,
                         json={'name': 'Pets', 'description': 'Pet food & vet', 'color': '#22aa88'})
        data = self.preview()
        self.assertIn('Pets', data['categories'])
        self.assertEqual(data['colors']['Pets'], '#22aa88')
        rows = data['transactions']
        for row in rows:
            if row['merchant'] == 'Zepto Marketplace':
                row['category'] = 'Pets'
        self.client.post('/api/v1/transactions/confirm', headers=self.headers, json={'transactions': rows})
        again = {r['merchant']: r for r in self.preview()['transactions']}
        self.assertEqual(again['Zepto Marketplace']['category'], 'Pets')
        self.assertEqual(again['Zepto Marketplace']['source'], 'your_rule')

    def test_confirm_saves_learns_rule_and_can_be_deleted(self):
        rows = self.preview()['transactions']
        for row in rows:
            if row['merchant'] == 'Rahul Sharma':
                row['category'] = 'Friends & Family'   # the user's correction
        response = self.client.post('/api/v1/transactions/confirm', headers=self.headers,
                                    json={'transactions': rows})
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(response.get_json()['imported'], 4)
        self.assertEqual(response.get_json()['rules_learned'], 1)

        # The correction is applied automatically next time, and the rows are flagged as already saved.
        again = {r['merchant']: r for r in self.preview()['transactions']}
        self.assertEqual(again['Rahul Sharma']['category'], 'Friends & Family')
        self.assertEqual(again['Rahul Sharma']['source'], 'your_rule')
        self.assertTrue(all(r['duplicate'] for r in again.values()))

        imports = self.client.get('/api/v1/imports', headers=self.headers).get_json()['imports']
        self.assertEqual(len(imports), 1)
        self.assertEqual(imports[0]['period'], '1 Jun – 4 Jun 2026')
        self.assertEqual(imports[0]['spent'], 2284.5)

        detail = self.client.get(f"/api/v1/imports/{imports[0]['id']}", headers=self.headers).get_json()
        self.assertEqual(detail['by_category'][0]['name'], 'Groceries')       # largest spend first
        self.assertEqual(detail['by_category'][0]['share'], 54.0)
        self.assertEqual(len(detail['transactions']), 4)

        report = self.client.get(f"/api/v1/imports/{imports[0]['id']}/report", headers=self.headers)
        self.assertEqual(report.status_code, 200)
        self.assertTrue(report.data.startswith(b'PK'))  # an .xlsx is a zip file

        deleted = self.client.delete(f"/api/v1/imports/{imports[0]['id']}", headers=self.headers)
        self.assertEqual(deleted.get_json()['deleted_transactions'], 4)
        with app.app_context():
            self.assertEqual(Transaction.query.count(), 0)
            self.assertEqual(StatementImport.query.count(), 0)
            self.assertEqual(CategoryRule.query.count(), 1)  # learned rules are kept


if __name__ == '__main__':
    unittest.main()
