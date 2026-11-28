from flask import Flask, request, jsonify, send_file
from flask_jwt_extended import JWTManager, create_access_token, create_refresh_token, jwt_required, get_jwt_identity
import io
import os
from flask_cors import CORS
from dotenv import load_dotenv
from models import db, User, Category, Transaction, CategoryRule, StatementImport
from report import build_report
import categorizer
from statement_parser import parse_statement, StatementError, PasswordRequired
from datetime import timedelta, datetime
from sqlalchemy import text, inspect

load_dotenv()

app = Flask(__name__)
# All settings come from backend/.env (see backend/.env.example).
# SUPABASE_DATABASE_URL is the older name for DATABASE_URL and still works.
database_url = (os.getenv('DATABASE_URL') or os.getenv('SUPABASE_DATABASE_URL') or '').strip()
jwt_secret = (os.getenv('JWT_SECRET_KEY') or '').strip()

# Problems found while starting up. On a server (e.g. Vercel) crashing at import
# hides the reason, so instead we record it, answer requests with a clear error,
# and report it at /api/health (without revealing any secret values).
SETUP_PROBLEMS = []
if not database_url:
    SETUP_PROBLEMS.append('DATABASE_URL is not set (see backend/.env.example).')
elif '[YOUR' in database_url.upper() or 'YOUR-PASSWORD' in database_url.upper():
    SETUP_PROBLEMS.append('DATABASE_URL still contains the [YOUR-PASSWORD] placeholder.')
if not jwt_secret:
    SETUP_PROBLEMS.append('JWT_SECRET_KEY is not set (see backend/.env.example).')
if SETUP_PROBLEMS and not os.getenv('VERCEL'):
    raise RuntimeError(' '.join(SETUP_PROBLEMS) + ' Copy backend/.env.example to backend/.env and fill it in.')
if not database_url:
    database_url = 'sqlite://'        # placeholder so the app can start and report the problem
if not jwt_secret:
    import secrets
    jwt_secret = secrets.token_urlsafe(48)

if database_url.startswith('postgres://'):
    database_url = 'postgresql://' + database_url[len('postgres://'):]  # SQLAlchemy needs the long form

app.config['SQLALCHEMY_DATABASE_URI'] = database_url
app.config['JWT_SECRET_KEY'] = jwt_secret
if os.getenv('VERCEL'):
    # Serverless: each function instance is short-lived, so don't keep a pool;
    # Supabase's transaction pooler (port 6543) does the pooling.
    from sqlalchemy.pool import NullPool
    app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {'poolclass': NullPool}
    if database_url.startswith('postgresql'):
        app.config['SQLALCHEMY_ENGINE_OPTIONS']['connect_args'] = {'connect_timeout': 10}
else:
    # Hosted Postgres closes idle connections; check each one before use.
    app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {'pool_pre_ping': True, 'pool_recycle': 280}

# Optional local AI classifier for unknown merchants (needs PyTorch and ~2 GB RAM, so
# it is off unless ENABLE_AI_MODEL=true). Without it, saved corrections, built-in
# rules and person detection still categorize; unknown shops show as "Needs review".
AI_ENABLED = os.getenv('ENABLE_AI_MODEL', 'false').lower() in ('1', 'true', 'yes')
app.config['JWT_ACCESS_TOKEN_EXPIRES'] = timedelta(hours=1)
app.config['JWT_REFRESH_TOKEN_EXPIRES'] = timedelta(days=30)

db.init_app(app)
app.config['JWT_ERROR_MESSAGE_KEY'] = 'message'
jwt = JWTManager(app)


def init_db():
    with app.app_context():
        print(f'Initializing database schema at: {app.config["SQLALCHEMY_DATABASE_URI"]}')
        db.create_all()
        print('Database schema initialized successfully')


def ensure_db_ready():
    with app.app_context():
        try:
            db.session.execute(text('SELECT 1 FROM users LIMIT 1'))
            return True
        except Exception as exc:
            if 'UndefinedTable' in str(exc) or 'does not exist' in str(exc):
                init_db()
                db.session.remove()
                return True
            raise


def migrate_db():
    """Small in-place upgrades for databases created before a column existed."""
    with app.app_context():
        columns = {c['name'] for c in inspect(db.engine).get_columns('transactions')}
        if 'import_id' not in columns:
            db.session.execute(text('ALTER TABLE transactions ADD COLUMN import_id INTEGER '
                                    'REFERENCES statement_imports(id)'))
            db.session.commit()
            print('Added transactions.import_id')

        # Statement transactions saved before uploads were tracked: group each
        # save (same user, saved within the same minute) into one "Earlier upload".
        legacy = Transaction.query.filter(Transaction.source == 'statement',
                                          Transaction.import_id.is_(None)).all()
        groups = {}
        for t in legacy:
            stamp = t.created_at.strftime('%Y-%m-%d %H:%M') if t.created_at else ''
            groups.setdefault((t.user_id, stamp), []).append(t)
        for (user_id, _), txns in groups.items():
            record = StatementImport(user_id=user_id, file_names='Earlier upload',
                                     start_date=min(t.date for t in txns), end_date=max(t.date for t in txns))
            if txns[0].created_at:
                record.created_at = txns[0].created_at
            db.session.add(record)
            db.session.flush()
            for t in txns:
                t.import_id = record.id
        if groups:
            db.session.commit()
            print(f'Grouped {len(legacy)} earlier statement transactions into {len(groups)} upload(s)')


def _safe_error(exc):
    """First line of an error message, with the database password blanked out."""
    from urllib.parse import urlparse, unquote
    text_value = str(exc).strip().split('\n')[0]
    try:
        password = urlparse(database_url).password
    except ValueError:
        password = None
    for secret in filter(None, {password, unquote(password) if password else None, jwt_secret}):
        text_value = text_value.replace(secret, '***')
    return text_value[:300]


DB_READY = False


def prepare_database():
    """Create/upgrade tables. Records (rather than raises) a failure so it can be reported."""
    global DB_READY
    try:
        init_db()
        migrate_db()
        DB_READY = True
        SETUP_PROBLEMS[:] = [p for p in SETUP_PROBLEMS if not p.startswith('Database connection failed')]
    except Exception as exc:
        with app.app_context():
            db.session.remove()
        message = f'Database connection failed: {_safe_error(exc)}'
        print(message)
        SETUP_PROBLEMS[:] = [p for p in SETUP_PROBLEMS if not p.startswith('Database connection failed')]
        SETUP_PROBLEMS.append(message)
        if not os.getenv('VERCEL'):
            raise


if not SETUP_PROBLEMS:
    prepare_database()


@app.before_request
def report_setup_problems():
    """Answer with the setup problem (as JSON) instead of failing obscurely."""
    if request.method == 'OPTIONS' or request.path in ('/', '/api/health'):
        return None
    config_problems = [p for p in SETUP_PROBLEMS if not p.startswith('Database connection failed')]
    if not config_problems and not DB_READY:
        prepare_database()          # e.g. the database was paused or briefly unreachable
    if SETUP_PROBLEMS:
        return jsonify({'message': 'The server is not set up correctly: ' + ' '.join(SETUP_PROBLEMS)}), 503
    return None


@app.route('/api/health', methods=['GET'])
def health():
    """Setup check for deployments. Shows which settings are present, never their values."""
    connected, db_error = False, None
    if database_url != 'sqlite://':
        try:
            with app.app_context():
                db.session.execute(text('SELECT 1'))
                db.session.remove()
            connected = True
        except Exception as exc:
            db_error = _safe_error(exc)
    return jsonify({
        'database_url_set': bool(os.getenv('DATABASE_URL') or os.getenv('SUPABASE_DATABASE_URL')),
        'jwt_secret_set': bool(os.getenv('JWT_SECRET_KEY')),
        'database_connected': connected,
        'database_error': db_error,
        'tables_ready': DB_READY,
        'problems': SETUP_PROBLEMS,
    }), 200 if connected and not SETUP_PROBLEMS else 503

@jwt.expired_token_loader
def expired_token_callback(jwt_header, jwt_payload):
    return jsonify({'message': 'Expired access token'}), 401

@jwt.invalid_token_loader
def invalid_token_callback(error):
    return jsonify({'message': error}), 422

@jwt.unauthorized_loader
def missing_token_callback(error):
    return jsonify({'message': error}), 401

@jwt.revoked_token_loader
def revoked_token_callback(jwt_header, jwt_payload):
    return jsonify({'message': 'Token has been revoked'}), 401

# Configure CORS to allow frontend origin and Content-Type header
# Only the frontend(s) listed in FRONTEND_ORIGINS may call the API from a browser.
frontend_origins = [o.strip() for o in os.getenv(
    'FRONTEND_ORIGINS', 'http://localhost:5173,http://127.0.0.1:5173').split(',') if o.strip()]
CORS(app, resources={r"/*": {"origins": frontend_origins, "allow_headers": ["Content-Type", "Authorization"], "methods": ["GET", "POST", "PUT", "DELETE", "OPTIONS"], "expose_headers": ["Content-Disposition"]}})
@app.route("/")
def home():
    return "Welcome to the Personal Finance Tracker API"

# Authentication Routes

# Explicitly handle OPTIONS for CORS preflight
@app.route('/api/auth/register', methods=['POST', 'OPTIONS'])
def register():
    if request.method == 'OPTIONS':
        # CORS preflight
        return '', 204

    data = request.get_json()

    if not data or not data.get('email') or not data.get('password'):
        return jsonify({'message': 'Email and password are required'}), 400

    email = data['email']
    password = data['password']

    try:
        ensure_db_ready()
    except Exception as exc:
        return jsonify({'message': f'Database unavailable: {str(exc)}'}), 503

    # Check if user already exists
    try:
        if User.query.filter_by(email=email).first():
            return jsonify({'message': 'User already exists'}), 409
    except Exception as exc:
        return jsonify({'message': f'Database unavailable: {str(exc)}'}), 503

    # Create new user
    user = User(email=email)
    user.set_password(password)

    try:
        db.session.add(user)
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        return jsonify({'message': f'Database unavailable: {str(exc)}'}), 503

    # Create tokens
    access_token = create_access_token(identity=str(user.id))
    refresh_token = create_refresh_token(identity=str(user.id))

    return jsonify({
        'message': 'User created successfully',
        'access_token': access_token,
        'refresh_token': refresh_token,
        'user': user.to_dict()
    }), 201

@app.route('/api/auth/login', methods=['POST'])
def login():
    data = request.get_json()

    if not data or not data.get('email') or not data.get('password'):
        return jsonify({'message': 'Email and password are required'}), 400

    email = data['email']
    password = data['password']

    try:
        ensure_db_ready()
        user = User.query.filter_by(email=email).first()
    except Exception as exc:
        return jsonify({'message': f'Database unavailable: {str(exc)}'}), 503

    if not user or not user.check_password(password):
        return jsonify({'message': 'Invalid credentials'}), 401

    # Create tokens
    access_token = create_access_token(identity=str(user.id))
    refresh_token = create_refresh_token(identity=str(user.id))

    return jsonify({
        'message': 'Login successful',
        'access_token': access_token,
        'refresh_token': refresh_token,
        'user': user.to_dict()
    }), 200

@app.route('/api/auth/refresh', methods=['POST'])
@jwt_required(refresh=True)
def refresh():
    current_user_id = str(get_jwt_identity())
    access_token = create_access_token(identity=current_user_id)

    return jsonify({
        'access_token': access_token
    }), 200

@app.route('/api/auth/profile', methods=['GET'])
@jwt_required()
def get_profile():
    current_user_id = get_jwt_identity()
    try:
        ensure_db_ready()
        user = db.session.get(User, int(current_user_id))
    except Exception as exc:
        return jsonify({'message': f'Database unavailable: {str(exc)}'}), 503

    if not user:
        return jsonify({'message': 'User not found'}), 404

    return jsonify({
        'user': user.to_dict()
    }), 200

# Expense Routes
@app.route('/api/v1/dashboard', methods=['GET', 'OPTIONS'])
@jwt_required(optional=True)
def get_dashboard_summary():
    if request.method == 'OPTIONS':
        return '', 204

    current_user_id = get_jwt_identity()
    if not current_user_id:
        return jsonify({'message': 'Unauthorized'}), 401

    user_id = int(current_user_id)

    expenses = Transaction.query.filter_by(user_id=user_id, transaction_type='expense').all()
    total_spent = sum(expense.amount for expense in expenses)

    current_month_start = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    monthly_expenses = Transaction.query.filter(
        Transaction.user_id == user_id,
        Transaction.transaction_type == 'expense',
        Transaction.date >= current_month_start
    ).all()
    monthly_spent = sum(expense.amount for expense in monthly_expenses)

    category_totals = {}
    for expense in expenses:
        if expense.category:
            category_totals[expense.category.name] = category_totals.get(expense.category.name, 0) + expense.amount

    highest_category = None
    if category_totals:
        highest_category = max(category_totals, key=category_totals.get)

    return jsonify({
        'totalSpent': round(total_spent, 2),
        'monthlySpent': round(monthly_spent, 2),
        'highestCategory': highest_category or 'N/A',
        'transactions': len(expenses)
    }), 200

@app.route('/api/v1/analytics/category', methods=['GET', 'OPTIONS'])
@jwt_required(optional=True)
def get_category_analytics():
    if request.method == 'OPTIONS':
        return '', 204

    current_user_id = get_jwt_identity()
    if not current_user_id:
        return jsonify({'message': 'Unauthorized'}), 401

    user_id = int(current_user_id)
    expenses = Transaction.query.filter_by(user_id=user_id, transaction_type='expense').all()

    totals = {}
    for expense in expenses:
        if expense.category:
            totals[expense.category.name] = totals.get(expense.category.name, 0) + expense.amount

    if not totals:
        return jsonify({'categories': []}), 200

    total_spent = sum(totals.values())
    series = []
    for name, amount in totals.items():
        series.append({
            'name': name,
            'amount': round(amount, 2),
            'percentage': round((amount / total_spent) * 100, 1) if total_spent else 0
        })

    return jsonify({'categories': sorted(series, key=lambda item: item['amount'], reverse=True)}), 200

@app.route('/api/v1/analytics/daily', methods=['GET', 'OPTIONS'])
@jwt_required(optional=True)
def get_daily_analytics():
    if request.method == 'OPTIONS':
        return '', 204

    current_user_id = get_jwt_identity()
    if not current_user_id:
        return jsonify({'message': 'Unauthorized'}), 401

    user_id = int(current_user_id)
    today = datetime.now().date()
    start_date = today - timedelta(days=6)

    expenses = Transaction.query.filter(
        Transaction.user_id == user_id,
        Transaction.transaction_type == 'expense',
        Transaction.date >= datetime.combine(start_date, datetime.min.time())
    ).all()

    daily_totals = {}
    for expense in expenses:
        day_key = expense.date.date().strftime('%a') if expense.date else 'Unknown'
        daily_totals[day_key] = daily_totals.get(day_key, 0) + expense.amount

    labels = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
    values = []
    for label in labels:
        values.append(round(daily_totals.get(label, 0), 2))

    return jsonify({'labels': labels, 'values': values}), 200

@app.route('/api/v1/analytics/recent', methods=['GET', 'OPTIONS'])
@jwt_required(optional=True)
def get_recent_transactions():
    if request.method == 'OPTIONS':
        return '', 204

    current_user_id = get_jwt_identity()
    if not current_user_id:
        return jsonify({'message': 'Unauthorized'}), 401

    user_id = int(current_user_id)
    recent_expenses = Transaction.query.filter_by(user_id=user_id, transaction_type='expense').order_by(Transaction.date.desc(), Transaction.created_at.desc()).limit(5).all()

    return jsonify({
        'transactions': [expense.to_dict() for expense in recent_expenses]
    }), 200

@app.route('/api/v1/expenses', methods=['GET', 'OPTIONS'])
@jwt_required(optional=True)
def get_expenses():
    if request.method == 'OPTIONS':
        return '', 204
    
    # JWT is required for actual GET request
    current_user_id = get_jwt_identity()
    if not current_user_id:
        return jsonify({'message': 'Unauthorized'}), 401
    
    expenses = Transaction.query.filter_by(user_id=int(current_user_id), transaction_type='expense').all()
    
    return jsonify({
        'expenses': [expense.to_dict() for expense in expenses]
    }), 200

def parse_input_date(value):
    """Turn a date from the UI ('2026-10-12' or an ISO datetime) into a datetime."""
    if not value:
        return datetime.now()
    if isinstance(value, datetime):
        return value
    text_value = str(value).strip().replace('Z', '+00:00')
    try:
        parsed = datetime.fromisoformat(text_value)
    except ValueError:
        raise ValueError(f'Invalid date: {value!r}. Use YYYY-MM-DD.')
    return parsed.replace(tzinfo=None)


@app.route('/api/v1/expenses', methods=['POST', 'OPTIONS'])
@jwt_required(optional=True)
def create_expense():
    if request.method == 'OPTIONS':
        return '', 204
    
    # JWT is required for actual POST request
    current_user_id = get_jwt_identity()
    if not current_user_id:
        return jsonify({'message': 'Unauthorized'}), 401
    data = request.get_json()
    
    if not data or not data.get('amount') or not data.get('description') or not data.get('category_id'):
        return jsonify({'message': 'Amount, description, and category_id are required'}), 400
    
    try:
        expense = Transaction(
            amount=float(data['amount']),
            description=data['description'],
            transaction_type='expense',
            date=parse_input_date(data.get('date')),
            user_id=int(current_user_id),
            category_id=int(data['category_id'])
        )
        
        db.session.add(expense)
        db.session.commit()
        
        return jsonify({
            'message': 'Expense created successfully',
            'expense': expense.to_dict()
        }), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({'message': f'Error creating expense: {str(e)}'}), 500

@app.route('/api/v1/expenses/<int:expense_id>', methods=['PUT', 'OPTIONS'])
@jwt_required(optional=True)
def update_expense(expense_id):
    if request.method == 'OPTIONS':
        return '', 204
    
    # JWT is required for actual PUT request
    current_user_id = get_jwt_identity()
    if not current_user_id:
        return jsonify({'message': 'Unauthorized'}), 401
    expense = Transaction.query.filter_by(id=expense_id, user_id=int(current_user_id)).first()
    
    if not expense:
        return jsonify({'message': 'Expense not found'}), 404
    
    data = request.get_json()
    
    try:
        if 'amount' in data:
            expense.amount = float(data['amount'])
        if 'description' in data:
            expense.description = data['description']
        if 'category_id' in data:
            expense.category_id = int(data['category_id'])
        if 'date' in data:
            expense.date = parse_input_date(data['date'])
        
        db.session.commit()
        
        return jsonify({
            'message': 'Expense updated successfully',
            'expense': expense.to_dict()
        }), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'message': f'Error updating expense: {str(e)}'}), 500

@app.route('/api/v1/expenses/<int:expense_id>', methods=['DELETE', 'OPTIONS'])
@jwt_required(optional=True)
def delete_expense(expense_id):
    if request.method == 'OPTIONS':
        return '', 204
    
    # JWT is required for actual DELETE request
    current_user_id = get_jwt_identity()
    if not current_user_id:
        return jsonify({'message': 'Unauthorized'}), 401
    expense = Transaction.query.filter_by(id=expense_id, user_id=int(current_user_id)).first()
    
    if not expense:
        return jsonify({'message': 'Expense not found'}), 404
    
    try:
        db.session.delete(expense)
        db.session.commit()
        
        return jsonify({'message': 'Expense deleted successfully'}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'message': f'Error deleting expense: {str(e)}'}), 500

# Category Routes
@app.route('/api/v1/categories', methods=['GET', 'OPTIONS'])
@jwt_required(optional=True)
def get_categories():
    if request.method == 'OPTIONS':
        return '', 204
    
    # JWT is required for actual GET request
    current_user_id = get_jwt_identity()
    if not current_user_id:
        return jsonify({'message': 'Unauthorized'}), 401
    ensure_default_categories(int(current_user_id))
    categories = Category.query.filter_by(user_id=int(current_user_id)).all()
    
    return jsonify({
        'categories': [category.to_dict() for category in categories]
    }), 200

@app.route('/api/v1/categories', methods=['POST', 'OPTIONS'])
@jwt_required(optional=True)
def create_category():
    if request.method == 'OPTIONS':
        return '', 204
    
    # JWT is required for actual POST request
    current_user_id = get_jwt_identity()
    if not current_user_id:
        return jsonify({'message': 'Unauthorized'}), 401
    data = request.get_json()
    
    if not data or not data.get('name'):
        return jsonify({'message': 'Name is required'}), 400
    
    try:
        category = Category(
            name=data['name'],
            description=data.get('description', ''),
            color=data.get('color', '#3498db'),
            user_id=int(current_user_id)
        )
        
        db.session.add(category)
        db.session.commit()
        
        return jsonify({
            'message': 'Category created successfully',
            'category': category.to_dict()
        }), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({'message': f'Error creating category: {str(e)}'}), 500


# Statement import: preview (parse + categorize, nothing saved) -> confirm (save + learn)

def ensure_default_categories(user_id):
    """Create any of the standard categories the user doesn't have yet."""
    # "Transfers to People" was renamed to "Friends & Family".
    old_names = {c.name.lower(): c for c in Category.query.filter_by(user_id=user_id).all()}
    if 'transfers to people' in old_names and 'friends & family' not in old_names:
        old_names['transfers to people'].name = 'Friends & Family'
        old_names['transfers to people'].description = 'Friends & Family'
        CategoryRule.query.filter_by(user_id=user_id, category_name='Transfers to People') \
            .update({'category_name': 'Friends & Family'})
        db.session.commit()
    existing = {c.name.lower() for c in Category.query.filter_by(user_id=user_id).all()}
    added = False
    for name, color in categorizer.CATEGORIES:
        if name.lower() not in existing:
            db.session.add(Category(name=name, description=name, color=color, user_id=user_id))
            added = True
    if added:
        db.session.commit()


def _user_categories(user_id):
    """Category names and colours for this user: the built-in ones first, then their own."""
    ensure_default_categories(user_id)
    names = list(categorizer.CATEGORY_NAMES)
    colors = dict(categorizer.CATEGORY_COLORS)
    builtin = {n.lower() for n in names}
    for c in Category.query.filter_by(user_id=user_id).order_by(Category.name).all():
        if c.name.lower() not in builtin:
            names.append(c.name)
            colors[c.name] = c.color or '#94a3b8'
    return names, colors


def _user_rules(user_id):
    return [(r.keyword, r.category_name) for r in CategoryRule.query.filter_by(user_id=user_id).all()]


@app.route('/api/v1/transactions/preview', methods=['POST', 'OPTIONS'])
@jwt_required(optional=True)
def preview_statement():
    """Parse + categorize uploaded statements (nothing is saved).

    Works without logging in (guest mode): guests get the built-in rules and
    categories; signed-in users also get their saved corrections, their own
    categories and "already saved" duplicate checks.
    """
    if request.method == 'OPTIONS':
        return '', 204
    current_user_id = get_jwt_identity()
    user_id = int(current_user_id) if current_user_id else None

    # One or more statements: files[] with optional password_<index> per file.
    uploads = [f for f in request.files.getlist('files') if f and f.filename]
    if not uploads and request.files.get('file'):
        uploads = [request.files['file']]  # older single-file form
    if not uploads:
        return jsonify({'message': 'Please choose at least one statement file'}), 400
    if len(uploads) > 6:
        return jsonify({'message': 'Please upload at most 6 statements at a time'}), 400

    rows, files = [], []
    for index, upload in enumerate(uploads):
        password = request.form.get(f'password_{index}') or (request.form.get('password') if index == 0 else None)
        info = {'index': index, 'name': upload.filename, 'status': 'ok', 'message': '', 'count': 0}
        try:
            parsed = parse_statement(upload, upload.filename, password)
            for row in parsed:
                row['file'] = upload.filename
            rows.extend(parsed)
            info['count'] = len(parsed)
        except PasswordRequired as exc:
            info.update(status='password_required', message=str(exc))
        except StatementError as exc:
            info.update(status='error', message=str(exc))
        if info['status'] != 'ok':
            app.logger.warning('Statement preview (%s): %s', upload.filename.rsplit('.', 1)[-1], info['message'])
        files.append(info)

    if not rows:
        # Nothing readable: report per-file problems (e.g. passwords needed).
        return jsonify({'message': 'No transactions could be read from the uploaded file(s).',
                        'files': files, 'transactions': [],
                        'password_required': any(f['status'] == 'password_required' for f in files)}), 400

    user_rules = _user_rules(user_id) if user_id else []
    model_error = categorizer.categorize_rows(rows, user_rules, use_model=AI_ENABLED)

    # The same payment can show up in two uploads (e.g. a UPI-app history and
    # the bank statement for that account).
    rows.sort(key=lambda r: (r['date'], r['file']))
    categorizer.find_cross_file_duplicates(rows)

    # ...or may already be saved from an earlier upload.
    start = datetime.combine(min(r['date'] for r in rows), datetime.min.time())
    end = datetime.combine(max(r['date'] for r in rows), datetime.max.time())
    saved = {}
    previous = Transaction.query.filter(Transaction.user_id == user_id, Transaction.date >= start,
                                        Transaction.date <= end).all() if user_id else []
    for t in previous:
        saved.setdefault((t.date.date(), round(t.amount, 2), t.transaction_type), []).append(t.description)

    transactions = []
    for idx, row in enumerate(rows):
        description = row['description'][:200]
        candidates = saved.get((row['date'], round(row['amount'], 2), row['type']), [])
        match = next((d for d in candidates if categorizer.same_payee(d, description)), None)
        if match is not None:
            candidates.remove(match)  # one saved transaction hides at most one new row
        duplicate_reason = 'saved' if match is not None else ('other_file' if row.get('duplicate_of') else None)
        transactions.append({
            'id': idx,
            'date': row['date'].isoformat(),
            'description': description,
            'amount': round(row['amount'], 2),
            'type': row['type'],
            'category': row['category'],
            'suggested_category': row['category'],
            'source': row['source'],
            'merchant': row['merchant'],
            'rule_key': row['rule_key'],
            'file': row['file'],
            'duplicate': duplicate_reason is not None,
            'duplicate_reason': duplicate_reason,
            'duplicate_of': row.get('duplicate_of'),
        })

    if user_id:
        category_names, category_colors = _user_categories(user_id)
    else:
        category_names, category_colors = list(categorizer.CATEGORY_NAMES), dict(categorizer.CATEGORY_COLORS)
    return jsonify({
        'files': files,
        'transactions': transactions,
        'categories': category_names,
        'colors': category_colors,
        'model_error': model_error,
    }), 200


@app.route('/api/v1/transactions/confirm', methods=['POST', 'OPTIONS'])
@jwt_required(optional=True)
def confirm_statement():
    if request.method == 'OPTIONS':
        return '', 204
    current_user_id = get_jwt_identity()
    if not current_user_id:
        return jsonify({'message': 'Unauthorized'}), 401
    user_id = int(current_user_id)

    data = request.get_json(silent=True) or {}
    rows = data.get('transactions') or []
    if not rows:
        return jsonify({'message': 'No transactions to save'}), 400

    ensure_db_ready()
    ensure_default_categories(user_id)
    categories = {c.name.lower(): c for c in Category.query.filter_by(user_id=user_id).all()}
    rules = {r.keyword: r for r in CategoryRule.query.filter_by(user_id=user_id).all()}

    file_names = sorted({str(r.get('file') or '').strip() for r in rows if r.get('file')})
    record = StatementImport(user_id=user_id, file_names=', '.join(file_names)[:500] or 'Statement')
    db.session.add(record)
    db.session.flush()

    imported, rules_learned = 0, 0
    dates = []
    try:
        for row in rows:
            try:
                txn_date = datetime.strptime(str(row['date']), '%Y-%m-%d')
                amount = abs(float(row['amount']))
            except (KeyError, TypeError, ValueError):
                continue
            category_name = str(row.get('category') or 'Other')
            category = categories.get(category_name.lower()) or categories['other']
            txn_type = 'income' if row.get('type') == 'income' else 'expense'

            db.session.add(Transaction(
                amount=amount,
                description=str(row.get('description') or 'Bank transaction')[:200],
                transaction_type=txn_type,
                date=txn_date,
                user_id=user_id,
                category_id=category.id,
                source='statement',
                import_id=record.id,
            ))
            dates.append(txn_date)
            imported += 1

            # The user changed the suggestion: remember it for next time.
            key = str(row.get('rule_key') or '').strip().upper()[:100]
            if key and category.name != row.get('suggested_category'):
                rule = rules.get(key)
                if rule:
                    rule.category_name = category.name
                else:
                    rule = CategoryRule(user_id=user_id, keyword=key, category_name=category.name)
                    db.session.add(rule)
                    rules[key] = rule
                rules_learned += 1
        if dates:
            record.start_date, record.end_date = min(dates), max(dates)
        else:
            db.session.delete(record)
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        return jsonify({'message': f'Error saving transactions: {exc}'}), 500

    return jsonify({
        'message': 'Transactions saved',
        'import_id': record.id if imported else None,
        'imported': imported,
        'rules_learned': rules_learned,
    }), 200


def _period_label(start, end):
    if not start:
        return 'No transactions'
    if start.date() == end.date():
        return start.strftime('%-d %b %Y')
    if start.year == end.year:
        return f"{start.strftime('%-d %b')} – {end.strftime('%-d %b %Y')}"
    return f"{start.strftime('%-d %b %Y')} – {end.strftime('%-d %b %Y')}"


def _import_summary(record, txns):
    dates = [t.date for t in txns if t.date]
    start, end = (min(dates), max(dates)) if dates else (record.start_date, record.end_date)
    return {
        'id': record.id,
        'files': [f for f in (record.file_names or '').split(', ') if f],
        'start_date': start.date().isoformat() if start else None,
        'end_date': end.date().isoformat() if end else None,
        'period': _period_label(start, end),
        'count': len(txns),
        'spent': round(sum(t.amount for t in txns if t.transaction_type == 'expense'), 2),
        'received': round(sum(t.amount for t in txns if t.transaction_type == 'income'), 2),
        'imported_at': record.created_at.isoformat() if record.created_at else None,
    }


def _current_user_id():
    current_user_id = get_jwt_identity()
    return int(current_user_id) if current_user_id else None


@app.route('/api/v1/imports', methods=['GET', 'OPTIONS'])
@jwt_required(optional=True)
def list_imports():
    """Saved uploads, newest period first, each with its date range and totals."""
    if request.method == 'OPTIONS':
        return '', 204
    user_id = _current_user_id()
    if not user_id:
        return jsonify({'message': 'Unauthorized'}), 401
    records = StatementImport.query.filter_by(user_id=user_id).all()
    txns_by_import = {}
    for t in Transaction.query.filter(Transaction.user_id == user_id, Transaction.import_id.isnot(None)).all():
        txns_by_import.setdefault(t.import_id, []).append(t)
    imports = [_import_summary(r, txns_by_import.get(r.id, [])) for r in records]
    imports = [i for i in imports if i['count'] > 0]  # all its transactions were deleted one by one
    imports.sort(key=lambda i: (i['end_date'] or '', i['id']), reverse=True)
    return jsonify({'imports': imports}), 200


def _ranked_totals(expenses, key_fn, limit=None):
    """Group expenses by key_fn -> [{name, amount, count, share}], largest first."""
    spent = sum(t.amount for t in expenses)
    groups = {}
    for t in expenses:
        name = key_fn(t)
        entry = groups.setdefault(name.upper(), {'name': name, 'amount': 0.0, 'count': 0})
        entry['amount'] += t.amount
        entry['count'] += 1
    ranked = sorted(groups.values(), key=lambda e: -e['amount'])[:limit]
    return [{**e, 'amount': round(e['amount'], 2),
             'share': round(e['amount'] / spent * 100, 1) if spent else 0} for e in ranked]


@app.route('/api/v1/imports/<int:import_id>', methods=['GET'])
@jwt_required(optional=True)
def get_import(import_id):
    """One saved upload's full analysis: totals, categories, top payees, transactions."""
    user_id = _current_user_id()
    if not user_id:
        return jsonify({'message': 'Unauthorized'}), 401
    record = StatementImport.query.filter_by(id=import_id, user_id=user_id).first()
    if not record:
        return jsonify({'message': 'Statement not found'}), 404
    txns = Transaction.query.filter_by(user_id=user_id, import_id=import_id) \
        .order_by(Transaction.date.desc(), Transaction.id.desc()).all()
    expenses = [t for t in txns if t.transaction_type == 'expense']
    category_name = lambda t: t.category.name if t.category else 'Other'
    return jsonify({
        **_import_summary(record, txns),
        'by_category': _ranked_totals(expenses, category_name),
        'top_payees': _ranked_totals(expenses, lambda t: categorizer.display_merchant(t.description), limit=10),
        'colors': _user_categories(user_id)[1],
        'transactions': [{
            'id': t.id,
            'date': t.date.date().isoformat() if t.date else None,
            'merchant': categorizer.display_merchant(t.description),
            'description': t.description,
            'category': category_name(t),
            'type': t.transaction_type,
            'amount': round(t.amount, 2),
        } for t in txns],
    }), 200


@app.route('/api/v1/imports/<int:import_id>', methods=['DELETE', 'OPTIONS'])
@jwt_required(optional=True)
def delete_import(import_id):
    """Delete one upload and every transaction it added. Learned rules are kept."""
    if request.method == 'OPTIONS':
        return '', 204
    user_id = _current_user_id()
    if not user_id:
        return jsonify({'message': 'Unauthorized'}), 401
    record = StatementImport.query.filter_by(id=import_id, user_id=user_id).first()
    if not record:
        return jsonify({'message': 'Upload not found'}), 404
    try:
        deleted = Transaction.query.filter_by(user_id=user_id, import_id=import_id).delete()
        db.session.delete(record)
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        return jsonify({'message': f'Error deleting upload: {exc}'}), 500
    return jsonify({'message': 'Upload deleted', 'deleted_transactions': deleted}), 200


@app.route('/api/v1/imports/<int:import_id>/report', methods=['GET', 'OPTIONS'])
@jwt_required(optional=True)
def download_import_report(import_id):
    """Excel report (summary, category chart, all transactions) for one upload."""
    if request.method == 'OPTIONS':
        return '', 204
    user_id = _current_user_id()
    if not user_id:
        return jsonify({'message': 'Unauthorized'}), 401
    record = StatementImport.query.filter_by(id=import_id, user_id=user_id).first()
    if not record:
        return jsonify({'message': 'Upload not found'}), 404
    txns = Transaction.query.filter_by(user_id=user_id, import_id=import_id).all()
    summary = _import_summary(record, txns)
    content = build_report(txns, summary['period'], ', '.join(summary['files']))
    start = summary['start_date'] or 'statement'
    end = summary['end_date'] or ''
    filename = f"spending-report_{start}_to_{end}.xlsx" if end and end != start else f"spending-report_{start}.xlsx"
    return send_file(io.BytesIO(content), as_attachment=True, download_name=filename,
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


@app.route('/api/v1/report', methods=['POST', 'OPTIONS'])
def report_from_rows():
    """Excel report for an analysis that isn't saved (guest mode). Nothing is stored."""
    if request.method == 'OPTIONS':
        return '', 204
    from types import SimpleNamespace
    data = request.get_json(silent=True) or {}
    rows = data.get('transactions') or []
    if not rows:
        return jsonify({'message': 'No transactions to put in the report'}), 400
    if len(rows) > 5000:
        return jsonify({'message': 'Too many transactions for one report'}), 400
    txns = []
    for index, row in enumerate(rows):
        try:
            txn_date = datetime.strptime(str(row['date']), '%Y-%m-%d')
            amount = abs(float(row['amount']))
        except (KeyError, TypeError, ValueError):
            continue
        txns.append(SimpleNamespace(
            id=index, date=txn_date, amount=amount,
            description=str(row.get('description') or 'Bank transaction')[:200],
            transaction_type='income' if row.get('type') == 'income' else 'expense',
            category=SimpleNamespace(name=str(row.get('category') or 'Other')[:50]),
        ))
    if not txns:
        return jsonify({'message': 'No valid transactions to put in the report'}), 400
    start, end = min(t.date for t in txns), max(t.date for t in txns)
    files = ', '.join(str(f) for f in (data.get('files') or []))[:300]
    content = build_report(txns, _period_label(start, end), files)
    suffix = start.strftime('%Y-%m-%d') + ('' if start == end else '_to_' + end.strftime('%Y-%m-%d'))
    return send_file(io.BytesIO(content), as_attachment=True, download_name=f'spending-report_{suffix}.xlsx',
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


@app.route('/api/v1/rules', methods=['GET', 'OPTIONS'])
@jwt_required(optional=True)
def list_rules():
    if request.method == 'OPTIONS':
        return '', 204
    current_user_id = get_jwt_identity()
    if not current_user_id:
        return jsonify({'message': 'Unauthorized'}), 401
    rules = CategoryRule.query.filter_by(user_id=int(current_user_id)).order_by(CategoryRule.keyword).all()
    return jsonify({'rules': [r.to_dict() for r in rules]}), 200


@app.route('/api/v1/rules/<int:rule_id>', methods=['DELETE', 'OPTIONS'])
@jwt_required(optional=True)
def delete_rule(rule_id):
    if request.method == 'OPTIONS':
        return '', 204
    current_user_id = get_jwt_identity()
    if not current_user_id:
        return jsonify({'message': 'Unauthorized'}), 401
    rule = CategoryRule.query.filter_by(id=rule_id, user_id=int(current_user_id)).first()
    if not rule:
        return jsonify({'message': 'Rule not found'}), 404
    db.session.delete(rule)
    db.session.commit()
    return jsonify({'message': 'Rule deleted'}), 200


def _warm_up_model():
    """Load the AI model in the background so the first upload isn't slow."""
    if not AI_ENABLED:
        return
    try:
        import txn_classifier
        txn_classifier._load()
        print('Transaction classifier model loaded')
    except Exception as exc:
        print(f'Transaction classifier not available: {exc}')


if __name__ =="__main__":
    # In debug mode Flask runs a reloader parent + a child; only warm up in the child.
    debug = os.getenv('FLASK_DEBUG', 'false').lower() in ('1', 'true', 'yes')
    if os.environ.get('WERKZEUG_RUN_MAIN') == 'true' or not debug:
        import threading
        threading.Thread(target=_warm_up_model, daemon=True).start()
    app.run(debug=os.getenv('FLASK_DEBUG', 'false').lower() in ('1', 'true', 'yes'),
            port=int(os.getenv('PORT', '5000')))