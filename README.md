# Personal Finance Tracker

Upload your monthly bank or UPI statements and see where your money went. The app
reads PDF, Excel and CSV statements, sorts every transaction into a category, and
keeps a history of each month you upload, with downloadable Excel reports.

Built for Indian bank statements and UPI app histories (HDFC, ICICI, SBI, Paytm/PhonePe-style
exports), but the parser understands most statements with a date, description and amount.

## Features

- **Statement upload** – PDF (including password-protected bank PDFs), Excel (`.xlsx`) and CSV.
  Upload statements from several accounts at once.
- **Automatic categorization** into 17 categories: Food & Dining, Groceries, Shopping,
  Bills & Recharges, Rent, Transport & Travel, Entertainment & Subscriptions, Health,
  Personal Care, Loan EMI, Credit Card Payment, Investments, Friends & Family,
  To a Person, Cash Withdrawal, Income, Other.
- **Review before saving** – every transaction is shown with its suggested category;
  fix anything that's wrong.
- **Learns from your corrections** – change a merchant's category once and future uploads
  use it automatically.
- **Duplicate protection** – flags transactions already saved, and the same payment
  appearing in two uploaded statements (e.g. a UPI app history and the bank statement).
- **History** – every saved upload with the dates it covers, money in / out, spending by
  category, top payees and all transactions. Download an Excel report or delete an upload.
- **Accounts** – each user's data is private to their login.

## How categorization works

Each transaction goes through these steps; the first one that matches wins:

1. **Your saved corrections** (learned from the review screen)
2. **Built-in rules** – 300+ Indian merchant names and patterns (Swiggy, Zepto, BESCOM, IRCTC, EMI, ATM…)
3. **Person detection** – payments to a person's name go to *To a Person* for you to decide
4. **Optional local AI model** (off by default) –
   [`SahilGoel/indian-txn-classifier`](https://huggingface.co/SahilGoel/indian-txn-classifier),
   a LoRA adapter on [`Qwen/Qwen2.5-0.5B`](https://huggingface.co/Qwen/Qwen2.5-0.5B), for unknown shops.
   Without it, unknown shops are marked *Needs review*.

Money received is categorized as *Income* unless you've saved a different rule for that payer.

## Tech stack

| Part | Technology |
|---|---|
| Frontend | React 19, Vite, Tailwind CSS |
| Backend | Python, Flask, Flask-JWT-Extended, SQLAlchemy |
| Database | PostgreSQL (Supabase) in production, SQLite for local development |
| Statement parsing | pdfplumber, openpyxl |
| Hosting | Vercel (frontend + backend as a Python function) |

## Project structure

```
├── api/index.py          # Vercel entry point for the Flask backend
├── vercel.json           # Vercel build + /api routing
├── requirements.txt      # Backend dependencies (used by Vercel)
├── backend/
│   ├── app.py            # Flask API: auth, expenses, upload preview/confirm, history, reports
│   ├── statement_parser.py  # Reads PDF / Excel / CSV statements
│   ├── categorizer.py    # Rules, person detection, learned corrections, duplicate matching
│   ├── report.py         # Excel report builder
│   ├── models.py         # Database tables
│   ├── txn_classifier.py # Optional local AI model
│   └── test_*.py         # Tests
└── frontend/
    └── src/components/   # Dashboard, Upload, History and other screens
```

## Run it locally

Requirements: Python 3.10+, Node.js 20+.

**Backend**

```bash
cd backend
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt          # optional AI model: pip install -r requirements-ai.txt
cp .env.example .env                     # then fill in the values (see below)
python app.py                            # http://127.0.0.1:5000
```

**Frontend** (in a second terminal)

```bash
cd frontend
npm install
cp .env.example .env.development
npm run dev                              # http://localhost:5173
```

**Tests**

```bash
cd backend && python -m unittest test_dashboard test_statement_import
```

The tests always use a temporary SQLite database, never the one in `.env`.

## Configuration

Backend settings live in `backend/.env` (template: [`backend/.env.example`](backend/.env.example)):

| Variable | Description |
|---|---|
| `DATABASE_URL` | Postgres connection string (Supabase → **Connect** → *Transaction pooler*), or `sqlite:///finance_tracker.db` for a local file |
| `JWT_SECRET_KEY` | Long random secret for signing logins: `python3 -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `FRONTEND_ORIGINS` | Comma-separated browser origins allowed to call the API (local development) |
| `FLASK_DEBUG` | `true` for local development only |
| `ENABLE_AI_MODEL` | `true` to use the optional AI model (needs `requirements-ai.txt` and ~2 GB RAM) |

The frontend's only setting, `VITE_API_URL`, is for local development; the deployed site
calls its own `/api`.

## Deploy (Vercel + Supabase)

1. **Database** – create a [Supabase](https://supabase.com) project. Under **Connect**, copy
   the *Transaction pooler* connection string (port 6543) and insert your database password.
2. **App** – in [Vercel](https://vercel.com), import this repository. Keep the root directory as
   the repository root (`vercel.json` builds the frontend and serves the backend under `/api`).
3. **Environment variables** in Vercel: `DATABASE_URL` and `JWT_SECRET_KEY`.
4. Deploy, open the site and register. Tables are created automatically on first use.

Vercel accepts uploads of up to ~4.5 MB per request; the app warns before larger uploads.

## Privacy

Statements are processed by your own backend and stored in your own database. No data is sent
to third-party AI services; the optional model runs locally on the server.
