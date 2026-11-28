"""Build a downloadable Excel report for a set of transactions."""
import io

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

import categorizer

INR = '"₹"#,##0.00'
HEADER_FILL = PatternFill('solid', fgColor='F1F5F9')
BOLD = Font(bold=True)
MUTED = Font(color='666666')


def _header(ws, row, values):
    for col, value in enumerate(values, start=1):
        cell = ws.cell(row=row, column=col, value=value)
        cell.font = BOLD
        cell.fill = HEADER_FILL


def _autosize(ws, widths):
    for col, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(col)].width = width


def build_report(transactions, period_label, file_names=''):
    """transactions: list of Transaction models. Returns xlsx bytes."""
    expenses = [t for t in transactions if t.transaction_type == 'expense']
    income = [t for t in transactions if t.transaction_type == 'income']
    spent = sum(t.amount for t in expenses)
    received = sum(t.amount for t in income)

    wb = Workbook()

    # ---------------------------------------------------------------- Summary
    ws = wb.active
    ws.title = 'Summary'
    ws['A1'] = 'Spending report'
    ws['A1'].font = Font(bold=True, size=16)
    ws['A2'] = period_label
    ws['A2'].font = Font(size=12)
    if file_names:
        ws['A3'] = f'From: {file_names}'
        ws['A3'].font = MUTED

    rows = [('Money out', spent), ('Money in', received), ('Net (in − out)', received - spent)]
    for i, (label, value) in enumerate(rows, start=5):
        ws.cell(row=i, column=1, value=label).font = BOLD
        ws.cell(row=i, column=2, value=round(value, 2)).number_format = INR
    ws.cell(row=8, column=1, value='Transactions').font = BOLD
    ws.cell(row=8, column=2, value=len(transactions))

    # Spending by category, largest first.
    by_category = {}
    for t in expenses:
        name = t.category.name if t.category else 'Other'
        amount, count = by_category.get(name, (0.0, 0))
        by_category[name] = (amount + t.amount, count + 1)
    ranked = sorted(by_category.items(), key=lambda item: -item[1][0])

    top = 10
    ws.cell(row=top, column=1, value='Spending by category').font = Font(bold=True, size=12)
    _header(ws, top + 1, ['Category', 'Amount', 'Share', 'Transactions'])
    for i, (name, (amount, count)) in enumerate(ranked, start=top + 2):
        ws.cell(row=i, column=1, value=name)
        ws.cell(row=i, column=2, value=round(amount, 2)).number_format = INR
        ws.cell(row=i, column=3, value=(amount / spent) if spent else 0).number_format = '0.0%'
        ws.cell(row=i, column=4, value=count)
    last_cat_row = top + 1 + len(ranked)

    if ranked:
        chart = BarChart()
        chart.type = 'bar'            # horizontal bars read best for category names
        chart.title = 'Spending by category'
        chart.legend = None           # one series: the title names it
        chart.y_axis.title = None
        chart.x_axis.title = None
        chart.y_axis.numFmt = '"₹"#,##0'
        chart.y_axis.majorGridlines = None
        chart.x_axis.scaling.orientation = 'maxMin'   # largest at the top
        data = Reference(ws, min_col=2, min_row=top + 1, max_row=last_cat_row)
        cats = Reference(ws, min_col=1, min_row=top + 2, max_row=last_cat_row)
        chart.add_data(data, titles_from_data=True)
        chart.set_categories(cats)
        chart.series[0].graphicalProperties.solidFill = '257DE0'
        chart.series[0].graphicalProperties.line.noFill = True
        chart.gapWidth = 60
        chart.height = max(6, 0.7 * len(ranked) + 2)
        chart.width = 16
        ws.add_chart(chart, 'F2')

    # Top payees.
    payees = {}
    for t in expenses:
        name = categorizer.display_merchant(t.description)
        amount, count, _ = payees.get(name.upper(), (0.0, 0, name))
        payees[name.upper()] = (amount + t.amount, count + 1, name)
    payee_top = last_cat_row + 2
    ws.cell(row=payee_top, column=1, value='Top people & places you paid').font = Font(bold=True, size=12)
    _header(ws, payee_top + 1, ['Paid to', 'Amount', 'Share', 'Transactions'])
    for i, (amount, count, name) in enumerate(
            sorted((v for v in payees.values()), key=lambda v: -v[0])[:15], start=payee_top + 2):
        ws.cell(row=i, column=1, value=name)
        ws.cell(row=i, column=2, value=round(amount, 2)).number_format = INR
        ws.cell(row=i, column=3, value=(amount / spent) if spent else 0).number_format = '0.0%'
        ws.cell(row=i, column=4, value=count)
    _autosize(ws, [32, 16, 10, 14])

    # ----------------------------------------------------------- Transactions
    tx = wb.create_sheet('Transactions')
    _header(tx, 1, ['Date', 'Paid to / from', 'Category', 'Type', 'Amount', 'Bank description'])
    for i, t in enumerate(sorted(transactions, key=lambda t: (t.date, t.id)), start=2):
        tx.cell(row=i, column=1, value=t.date.date() if t.date else None).number_format = 'DD MMM YYYY'
        tx.cell(row=i, column=2, value=categorizer.display_merchant(t.description))
        tx.cell(row=i, column=3, value=t.category.name if t.category else 'Other')
        tx.cell(row=i, column=4, value='Money in' if t.transaction_type == 'income' else 'Money out')
        signed = t.amount if t.transaction_type == 'income' else -t.amount
        tx.cell(row=i, column=5, value=round(signed, 2)).number_format = '"₹"#,##0.00;[Red]-"₹"#,##0.00'
        tx.cell(row=i, column=6, value=t.description)
    tx.freeze_panes = 'A2'
    tx.auto_filter.ref = f'A1:F{max(1, len(transactions) + 1)}'
    _autosize(tx, [14, 30, 26, 12, 14, 60])
    for row in tx.iter_rows(min_row=2, min_col=6, max_col=6):
        for cell in row:
            cell.alignment = Alignment(wrap_text=False)

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
