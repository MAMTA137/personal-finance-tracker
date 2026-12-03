"""Parse bank statements (Excel, CSV, PDF) into a list of transactions.

Each transaction is a dict: date (datetime.date), description (str),
amount (positive float) and type ('expense' for debits, 'income' for credits).
"""
import csv
import io
import re
from datetime import date, datetime


class StatementError(Exception):
    pass


class PasswordRequired(StatementError):
    pass


# ---------------------------------------------------------------- helpers

_DATE_FORMATS = [
    '%d/%m/%Y', '%d/%m/%y', '%d-%m-%Y', '%d-%m-%y', '%d.%m.%Y', '%d.%m.%y',
    '%Y-%m-%d', '%Y/%m/%d', '%d %b %Y', '%d-%b-%Y', '%d %b %y', '%d-%b-%y',
    '%d/%b/%Y', '%d/%b/%y', '%d %B %Y', '%d-%B-%Y', '%b %d, %Y', '%d %b, %Y',
]
_DATE_TOKEN = re.compile(
    r'^\s*(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}'
    r'|\d{4}-\d{2}-\d{2}'
    r'|\d{1,2}[ \-/][A-Za-z]{3,9}[ \-/,]+\d{2,4})'
)
# Indian (1,23,456.78) and western (123,456.78) grouping; two decimals required.
_AMOUNT = re.compile(r'(?<![\w.])\(?-?(?:\d{1,3}(?:,\d{2,3})+|\d+)\.\d{2}\)?(?:\s*(?:CR|DR|Cr|Dr)\b)?')


def parse_date(value):
    if value is None or value == '':
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = re.sub(r'\s+', ' ', str(value).strip())
    text = text.split(' ')[0] if re.match(r'^\d{4}-\d{2}-\d{2} \d', text) else text
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def parse_amount(value):
    """Return (amount, hint) where hint is 'cr', 'dr' or None. amount may be None."""
    if value is None or value == '':
        return None, None
    if isinstance(value, (int, float)):
        return float(value), None
    text = str(value).strip()
    hint = None
    m = re.search(r'\b(CR|DR)\.?\s*$', text, re.IGNORECASE)
    if m:
        hint = m.group(1).lower()
        text = text[:m.start()]
    negative = text.startswith('(') and text.endswith(')')
    text = re.sub(r'[^\d.\-]', '', text)
    if text in ('', '-', '.', '-.'):
        return None, hint
    try:
        amount = float(text)
    except ValueError:
        return None, hint
    return (-amount if negative else amount), hint


def _norm(header):
    return re.sub(r'[^a-z]', '', str(header or '').lower())


_HEADER_KEYS = {
    'date': ['txndate', 'transactiondate', 'trandate', 'date', 'postingdate', 'bookingdate', 'valuedate', 'valuedt'],
    'description': ['narration', 'description', 'particulars', 'transactiondetails', 'details',
                    'transactionremarks', 'remarks', 'transactionparticulars',
                    'name', 'payee', 'payeename', 'merchant', 'merchantname', 'paidto', 'beneficiary',
                    'beneficiaryname', 'to', 'counterparty'],
    'debit': ['withdrawalamt', 'withdrawalamount', 'withdrawal', 'withdrawals', 'debitamount', 'debitamt', 'debit', 'dr',
              'withdrawalamountinr', 'withdrawalinr', 'debitinr'],
    'credit': ['depositamt', 'depositamount', 'deposit', 'deposits', 'creditamount', 'creditamt', 'credit', 'cr',
               'depositamountinr', 'depositinr', 'creditinr'],
    'amount': ['amount', 'amountinr', 'transactionamount', 'txnamount', 'amountrs'],
    'drcr': ['drcr', 'crdr', 'type', 'transactiontype', 'debitcredit'],
    'balance': ['balance', 'closingbalance', 'balanceinr', 'runningbalance', 'availablebalance'],
    'status': ['status', 'transactionstatus', 'txnstatus'],
}
# Rows with these statuses never moved money (UPI apps list failed attempts too).
_SKIP_STATUSES = ('FAIL', 'DECLIN', 'CANCEL', 'REJECT', 'REVERS', 'EXPIRED')


def _map_headers(headers):
    """Find column indexes for the fields we need. Returns dict or None."""
    normed = [_norm(h) for h in headers]
    columns = {}
    for field, keys in _HEADER_KEYS.items():
        for key in keys:  # earlier keys are preferred (e.g. txn date over value date)
            for idx, h in enumerate(normed):
                if idx in columns.values():
                    continue
                if h == key or (len(key) > 4 and h.startswith(key)):
                    columns[field] = idx
                    break
            if field in columns:
                break
    if 'date' not in columns or 'description' not in columns:
        return None
    if not ({'debit', 'credit'} & columns.keys() or 'amount' in columns):
        return None
    return columns


def _rows_from_table(rows):
    """Convert a 2-D table (list of lists) into transactions."""
    transactions = []
    columns = None
    last = None
    for raw in rows:
        cells = ['' if c is None else c for c in raw]
        if columns is None:
            columns = _map_headers(cells)
            continue
        if not any(str(c).strip() for c in cells):
            continue
        get = lambda f: cells[columns[f]] if f in columns and columns[f] < len(cells) else None
        txn_date = parse_date(get('date'))
        description = re.sub(r'\s+', ' ', str(get('description') or '')).strip()

        if txn_date is None:
            # A wrapped narration line continues the previous transaction.
            if last is not None and description and not any(
                    parse_amount(get(f))[0] for f in ('debit', 'credit', 'amount')):
                last['description'] = f"{last['description']} {description}".strip()
            continue

        status = str(get('status') or '').strip().upper()
        if status and any(word in status for word in _SKIP_STATUSES):
            continue

        debit, _ = parse_amount(get('debit'))
        credit, _ = parse_amount(get('credit'))
        amount, hint = parse_amount(get('amount'))
        drcr = str(get('drcr') or '').strip().lower()
        amount_text = str(get('amount') or '').strip()

        if debit:
            txn = {'amount': abs(debit), 'type': 'expense'}
        elif credit:
            txn = {'amount': abs(credit), 'type': 'income'}
        elif amount and amount_text[:1] in '+-' and not drcr and not hint:
            # UPI-app style: "-70.00" is money out, "+400.00" is money in.
            txn = {'amount': abs(amount), 'type': 'income' if amount_text.startswith('+') else 'expense'}
        elif amount:
            is_credit = hint == 'cr' or drcr.startswith('c') or (amount > 0 and 'debit' not in columns and
                                                                 'drcr' not in columns and 'credit' in columns)
            if drcr.startswith('d') or hint == 'dr' or amount < 0:
                is_credit = False
            txn = {'amount': abs(amount), 'type': 'income' if is_credit else 'expense'}
        else:
            continue

        if description.lower() in ('', 'null', 'none', 'na', 'n/a', '-'):
            description = 'Unknown payee'
        txn.update(date=txn_date, description=description)
        transactions.append(txn)
        last = txn
    return transactions, columns is not None


# ---------------------------------------------------------------- formats

def _parse_excel(file_obj):
    from openpyxl import load_workbook
    try:
        workbook = load_workbook(file_obj, data_only=True, read_only=True)
    except Exception as exc:
        raise StatementError(f'Unable to read Excel file: {exc}')
    for sheet in workbook.worksheets:
        txns, found = _rows_from_table(list(sheet.iter_rows(values_only=True)))
        if found:
            return txns
    raise StatementError('Could not find the transaction table. The sheet needs columns like '
                         'Date, Narration/Description, and Withdrawal/Deposit or Amount.')


def _parse_xls(file_obj):
    raise StatementError('Old .xls files are not supported yet. Please open it in Excel and save as .xlsx, or upload the PDF.')


def _parse_csv(file_obj):
    raw = file_obj.read()
    text = raw.decode('utf-8-sig', errors='replace') if isinstance(raw, bytes) else raw
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=',;\t|')
    except csv.Error:
        dialect = csv.excel
    txns, found = _rows_from_table(list(csv.reader(io.StringIO(text), dialect)))
    if not found:
        raise StatementError('Could not find the transaction columns in the CSV file.')
    return txns


def _parse_pdf(file_obj, password=None):
    import pdfplumber
    from pdfminer.pdfdocument import PDFPasswordIncorrect

    try:
        pdf = pdfplumber.open(file_obj, password=password or '')
    except PDFPasswordIncorrect:
        raise PasswordRequired('This PDF is password-protected.' if not password else 'Incorrect PDF password.')
    except Exception as exc:
        if 'password' in str(exc).lower() or 'encrypt' in str(exc).lower():
            raise PasswordRequired('This PDF is password-protected.' if not password else 'Incorrect PDF password.')
        raise StatementError(f'Unable to read PDF file: {exc}')

    with pdf:
        # 1) Try real tables: most bank statements are drawn as tables.
        table_rows = []
        for page in pdf.pages:
            for table in page.extract_tables():
                table_rows.extend(table)
        if table_rows:
            txns, found = _rows_from_table(_merge_repeated_headers(table_rows))
            if found and txns:
                return txns
            # Tables whose column titles can't be read (e.g. SBI prints them as
            # white-on-purple graphics): work the columns out from the data.
            txns = _rows_from_headerless_table(table_rows)
            if txns:
                return txns

        # 2) Tables drawn without grid lines (e.g. HDFC): place each word in its
        #    column using the header row's positions.
        txns = _rows_from_layout(pdf.pages)
        if txns:
            return txns

        # 3) Fall back to reading plain text lines.
        lines = []
        for page in pdf.pages:
            lines.extend((page.extract_text(x_tolerance=1.5) or '').splitlines())

    if not any(line.strip() for line in lines):
        raise StatementError('No readable text found in this PDF. It may be a scanned image.')
    txns = _rows_from_text_lines(lines)
    if not txns:
        raise StatementError('Could not find any transactions in this PDF. Try downloading the statement '
                             'as Excel/CSV from your bank instead.')
    return txns


# ---------------------------------------------------------------- headerless tables

# Lines that aren't part of the payee description in some banks' "Details" cells.
_TXN_CODE_LINE = re.compile(r'^(WDL|DEP|CEMTEX|TFR|CLG|CHQ|INB|BY|TO)\b[A-Z /]*$', re.IGNORECASE)
_BRANCH_LINE = re.compile(r'^\d{8,}\s+AT\s+\d{3,}\b', re.IGNORECASE)   # "0097695162091 AT 51262 VEERA..."


def _clean_details_cell(text, wrap_width=0):
    """'WDL TFR\nUPI/DR/6297.../Blinkit/HD\nFC/blinkit.pa/UPIIn\n0097695162091 AT 51262 ...'
    -> 'UPI/DR/6297.../Blinkit/HDFC/blinkit.pa/UPIIn'. The cell wraps at a fixed width:
    a full-width line was cut mid-word (join without a space), a shorter line was
    cut at a space (join with one), e.g. 'MAMTA' + 'UM' -> 'MAMTA UM'."""
    lines = [l.strip() for l in str(text or '').split('\n') if l.strip()]
    if lines and _TXN_CODE_LINE.match(lines[0]) and len(lines) > 1:
        lines = lines[1:]
    kept = []
    for line in lines:
        if _BRANCH_LINE.match(line):
            break
        kept.append(line)
    text = ''
    for i, line in enumerate(kept):
        if i and wrap_width and len(kept[i - 1]) < wrap_width - 1:
            text += ' '
        text += line
    return text.strip() or ' '.join(lines)


def _rows_from_headerless_table(rows):
    """Read a statement table whose header row has no readable text.

    Columns are found from their contents: the first column full of dates, the
    column with the longest text (details), and number columns, the right-most
    being the balance. Of the other two number columns, the one that makes the
    balance go DOWN is Debit and the one that makes it go UP is Credit.
    """
    rows = [['' if c is None else str(c) for c in r] for r in rows if r]
    rows = [r for r in rows if any(parse_date(c) for c in r[:3])]
    if len(rows) < 2:
        return []
    width = max(len(r) for r in rows)
    rows = [r + [''] * (width - len(r)) for r in rows]

    def share(col, test):
        return sum(1 for r in rows if test(r[col].strip())) / len(rows)

    is_amount = lambda v: v in ('', '-') or _AMOUNT_WORD.match(v.replace(' ', '')) is not None
    date_col = next((c for c in range(width) if share(c, lambda v: parse_date(v) is not None) > 0.8), None)
    numeric = [c for c in range(width) if c != date_col and share(c, is_amount) > 0.95
               and share(c, lambda v: v not in ('', '-')) > 0]
    if date_col is None or len(numeric) < 2:
        return []
    text_cols = [c for c in range(width) if c not in numeric and c != date_col]
    if not text_cols:
        return []
    detail_col = max(text_cols, key=lambda c: sum(len(r[c]) for r in rows))
    balance_col = numeric[-1]
    amount_cols = numeric[:-1][-2:]

    def num(v):
        return parse_amount(v)[0] if v.strip() not in ('', '-') else None

    # Vote which amount column moves the running balance down (debit).
    votes = {c: 0 for c in amount_cols}
    for prev, cur in zip(rows, rows[1:]):
        b0, b1 = num(prev[balance_col]), num(cur[balance_col])
        if b0 is None or b1 is None:
            continue
        for c in amount_cols:
            a = num(cur[c])
            if a and abs(b0 - a - b1) < 0.01:
                votes[c] += 1      # balance went down by this amount
            elif a and abs(b0 + a - b1) < 0.01:
                votes[c] -= 1      # balance went up by this amount
    if len(amount_cols) == 2:
        debit_col, credit_col = sorted(amount_cols, key=lambda c: -votes[c])
        if votes[debit_col] <= 0 or votes[credit_col] >= 0 and votes[credit_col] == votes[debit_col]:
            debit_col, credit_col = amount_cols   # no evidence: Debit is usually listed first
    else:
        debit_col, credit_col = amount_cols[0], None

    # The longest line in the details column is the width the bank wraps at.
    wrap_width = max((len(line.strip()) for r in rows for line in r[detail_col].split('\n')), default=0)

    transactions = []
    for r in rows:
        txn_date = parse_date(r[date_col].strip())
        debit = num(r[debit_col])
        credit = num(r[credit_col]) if credit_col is not None else None
        if txn_date is None or not (debit or credit):
            continue
        transactions.append({
            'date': txn_date,
            'description': _clean_details_cell(r[detail_col], wrap_width) or 'Bank transaction',
            'amount': abs(debit or credit),
            'type': 'expense' if debit else 'income',
        })
    return transactions


# ---------------------------------------------------------------- layout reader

_LAYOUT_HEADERS = {
    'date': ('date', 'txndate', 'transactiondate', 'trandate', 'postingdate'),
    'narration': ('narration', 'description', 'particulars', 'details', 'remarks', 'transactiondetails'),
    'debit': ('withdrawal', 'withdrawals', 'debit', 'debits', 'dr', 'withdrawalamt', 'debitamount'),
    'credit': ('deposit', 'deposits', 'credit', 'credits', 'cr', 'depositamt', 'creditamount'),
    'balance': ('balance', 'closing', 'closingbalance', 'runningbalance'),
}
_LAYOUT_STOP = re.compile(r'STATEMENT SUMMARY|OPENING BALANCE|CLOSING BALANCE|BALANCE B/F|TOTAL\b|'
                          r'COMPUTER GENERATED|GENERATED ON|PAGE NO|END OF STATEMENT', re.IGNORECASE)
_AMOUNT_WORD = re.compile(r'^\(?-?(?:\d{1,3}(?:,\d{2,3})+|\d+)\.\d{2}\)?(?:CR|DR|Cr|Dr)?$')


def _layout_lines(page):
    """Words of a page grouped into lines (top to bottom), each sorted left to right."""
    words = page.extract_words(x_tolerance=1.5, y_tolerance=2, keep_blank_chars=False)
    lines = []
    for w in sorted(words, key=lambda w: (round(w['top']), w['x0'])):
        if lines and abs(lines[-1][0]['top'] - w['top']) <= 3:
            lines[-1].append(w)
        else:
            lines.append([w])
    return [sorted(line, key=lambda w: w['x0']) for line in lines]


def _find_layout_header(lines):
    """The header line and the x position where each known column starts."""
    for index, line in enumerate(lines):
        found = {}
        for w in line:
            key = _norm(w['text'])
            for field, names in _LAYOUT_HEADERS.items():
                if field not in found and key in names:
                    found[field] = w
        if {'date', 'debit', 'credit'} <= found.keys():
            return index, found
    return None, None


def _rows_from_layout(pages):
    """Read statements whose table has no grid lines, using column positions.

    The header row (Date / Narration / Withdrawal / Deposit / Balance) gives where
    each column starts. Amounts are matched to a column by their right edge, so a
    number in the Withdrawal column is money out and one in Deposit is money in;
    no guessing from balances is needed. Narration lines that wrap (even across a
    page break) are joined to their transaction.
    """
    transactions = []
    current = None
    columns = None
    header_top = None
    for page in pages:
        lines = _layout_lines(page)
        header_index, header = _find_layout_header(lines)
        if header is None:
            # Many banks print the column titles only on the first page: reuse the
            # last header's columns, reading below the same height (above it is the
            # repeated account/address block).
            if columns is None:
                continue
            body = [line for line in lines if line[0]['top'] > header_top]
            current = _read_layout_body(body, columns, transactions, current)
            continue
        header_top = header['date']['top'] - 4   # continuation pages' tables start about here
        # Numeric columns start at their header's left edge and run to the next header.
        numeric = sorted(((header[f]['x0'], f) for f in ('debit', 'credit', 'balance') if f in header))
        date_right = header['date']['x1'] + 2
        text_right = min(x for x, _ in numeric)
        # A reference/cheque or value-date column, if any, sits between the narration and the amounts.
        other_left = min([w['x0'] for w in lines[header_index]
                          if header.get('narration') is not w and w['x0'] > (header.get('narration') or header['date'])['x1']
                          and w['x0'] < text_right] or [text_right])
        columns = (numeric, date_right, other_left)
        current = _read_layout_body(lines[header_index + 1:], columns, transactions, current)
    return transactions


def _read_layout_body(lines, columns, transactions, current):
    """Read table lines into `transactions`; returns the transaction a following
    (wrapped) line would continue, so narrations can carry over a page break."""
    numeric, date_right, other_left = columns
    for line in lines:
        text = ' '.join(w['text'] for w in line)
        if _LAYOUT_STOP.search(text):
            return None                # summary / footer: the table on this page is over
        first = line[0]
        txn_date = parse_date(first['text']) if first['x0'] < date_right else None
        if txn_date is None and first['x0'] < date_right - 4:
            return current             # something in the date column that isn't a date: table ended
        narration = [w['text'] for w in line
                     if w['x0'] >= (first['x1'] if txn_date else 0) and w['x1'] <= other_left + 2
                     and not (txn_date and w is first)]
        if txn_date is None:
            if current is not None and narration:
                current['description'] = f"{current['description']} {' '.join(narration)}".strip()
            continue

        amounts = {}
        for w in line:
            if w['x0'] < other_left or not _AMOUNT_WORD.match(w['text']):
                continue
            column = None
            for x, field in numeric:
                if w['x1'] >= x:
                    column = field     # the right-most column whose start is left of the number's end
            amounts.setdefault(column, parse_amount(w['text'])[0])
        debit, credit = amounts.get('debit'), amounts.get('credit')
        if not debit and not credit:
            current = None
            continue
        current = {
            'date': txn_date,
            'description': ' '.join(narration) or 'Bank transaction',
            'amount': abs(debit or credit),
            'type': 'expense' if debit else 'income',
        }
        transactions.append(current)
    return current


def _merge_repeated_headers(rows):
    """Tables split across pages repeat the header; keep only the first one."""
    out, header = [], None
    for row in rows:
        if header is None and _map_headers(['' if c is None else c for c in row]):
            header = [_norm(c) for c in row]
            out.append(row)
        elif header is not None and [_norm(c) for c in row] == header:
            continue
        else:
            out.append(row)
    return out


_SKIP_LINE = re.compile(r'OPENING BALANCE|CLOSING BALANCE|BALANCE B/F|BALANCE FORWARD|BROUGHT FORWARD|'
                        r'CARRIED FORWARD|STATEMENT SUMMARY|TOTAL\b|PAGE \d', re.IGNORECASE)


def _rows_from_text_lines(lines):
    """Parse lines like '01/11/2026 UPI/SWIGGY/... 450.00 12,345.67'.

    The last amount on a line is taken as the running balance and the one
    before it as the transaction amount; whether it was a debit or a credit is
    worked out from how the balance changed.
    """
    transactions = []
    prev_balance = None
    current = None
    for line in lines:
        line = line.strip()
        if not line:
            continue
        upper = line.upper()
        if 'OPENING BALANCE' in upper or 'BALANCE B/F' in upper or 'BROUGHT FORWARD' in upper:
            amounts = _AMOUNT.findall(line)
            if amounts:
                prev_balance = parse_amount(amounts[-1])[0]
            current = None
            continue
        if _SKIP_LINE.search(line):
            current = None
            continue

        m = _DATE_TOKEN.match(line)
        txn_date = parse_date(m.group(1)) if m else None
        if txn_date is None:
            # Continuation of the previous narration (only short text lines).
            if current is not None and not _AMOUNT.search(line) and len(line) < 80:
                current['description'] = f"{current['description']} {line}".strip()
            continue

        rest = line[m.end():].strip()
        # Drop a second (value) date right after the first.
        m2 = _DATE_TOKEN.match(rest)
        if m2 and parse_date(m2.group(1)):
            rest = rest[m2.end():].strip()

        amounts = list(_AMOUNT.finditer(rest))
        if not amounts:
            current = None
            continue
        description = rest[:amounts[0].start()].strip(' -|')
        values = [parse_amount(a.group(0)) for a in amounts]

        if len(values) >= 2:
            amount, hint = values[-2]
            balance = values[-1][0]
        else:
            (amount, hint), balance = values[0], None
        if amount is None:
            continue

        if hint in ('cr', 'dr'):
            is_credit = hint == 'cr'
        elif balance is not None and prev_balance is not None:
            is_credit = balance > prev_balance
        else:
            is_credit = bool(re.search(r'\b(CREDIT|SALARY|REFUND|INTEREST|INT\.PD|CASHBACK|REVERSAL)\b', upper))
        if balance is not None:
            prev_balance = balance

        current = {
            'date': txn_date,
            'description': re.sub(r'\s+', ' ', description) or 'Bank transaction',
            'amount': abs(amount),
            'type': 'income' if is_credit else 'expense',
        }
        transactions.append(current)
    return transactions


def parse_statement(file_obj, filename, password=None):
    name = (filename or '').lower()
    if name.endswith('.xlsx') or name.endswith('.xlsm'):
        txns = _parse_excel(file_obj)
    elif name.endswith('.xls'):
        txns = _parse_xls(file_obj)
    elif name.endswith('.csv'):
        txns = _parse_csv(file_obj)
    elif name.endswith('.pdf'):
        txns = _parse_pdf(file_obj, password)
    else:
        raise StatementError('Please upload a PDF, Excel (.xlsx) or CSV bank statement.')
    txns = [t for t in txns if t['amount'] > 0]
    if not txns:
        raise StatementError('No transactions were found in this file.')
    return txns
