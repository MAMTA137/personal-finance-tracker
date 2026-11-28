import os
import unittest
from datetime import datetime, timedelta

import testing_env  # must come before `app`: switches to a throwaway test database
from app import app, db
from flask_jwt_extended import create_access_token
from models import Category, Transaction, User


class DashboardSummaryTestCase(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True)
        testing_env.assert_test_database(app)
        self.client = app.test_client()
        with app.app_context():
            db.drop_all()
            db.create_all()

    def tearDown(self):
        with app.app_context():
            db.session.remove()
            db.drop_all()
            db.engine.dispose()  # close connections before deleting the file
        if os.path.exists(testing_env.TEST_DB_PATH):
            os.remove(testing_env.TEST_DB_PATH)

    def test_dashboard_returns_summary_for_expenses(self):
        with app.app_context():
            user = User(email='dashboard@example.com')
            user.set_password('password123')
            db.session.add(user)
            db.session.commit()

            food_category = Category(name='Food', description='Food', color='#e74c3c', user_id=user.id)
            transport_category = Category(name='Transport', description='Transport', color='#3498db', user_id=user.id)
            db.session.add_all([food_category, transport_category])
            db.session.commit()

            current_month_date = datetime.now()
            previous_month_date = datetime.now() - timedelta(days=40)

            expenses = [
                Transaction(amount=120.0, description='Groceries', transaction_type='expense', date=current_month_date, user_id=user.id, category_id=food_category.id),
                Transaction(amount=80.0, description='Cafe', transaction_type='expense', date=current_month_date, user_id=user.id, category_id=food_category.id),
                Transaction(amount=50.0, description='Bus pass', transaction_type='expense', date=previous_month_date, user_id=user.id, category_id=transport_category.id),
            ]
            db.session.add_all(expenses)
            db.session.commit()

            token = create_access_token(identity=str(user.id))

        response = self.client.get(
            '/api/v1/dashboard',
            headers={'Authorization': f'Bearer {token}'}
        )

        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data['totalSpent'], 250.0)
        self.assertEqual(data['monthlySpent'], 200.0)
        self.assertEqual(data['highestCategory'], 'Food')
        self.assertEqual(data['transactions'], 3)


if __name__ == '__main__':
    unittest.main()
