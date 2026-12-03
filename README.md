# Personal Finance Tracker

Upload your monthly bank or UPI statements and see where your money went: every transaction
sorted into a category, a breakdown of your spending, and a history of every month you upload.

**Live app: [personal-finance-tracker-eight-umber.vercel.app](https://personal-finance-tracker-eight-umber.vercel.app/)**
– try it without signing up.

## Why I built this

For a long time I tracked my expenses in an Excel sheet, because I like knowing where my money
goes. But writing down every expense, every day, got messy and turned into too much work.

So I thought: what if I could just upload my bank statement at the end of the month and
immediately see the analysis? That's how this app started. You upload your statement (or
several, if you have more than one account), check the categories it suggests, and you get
your month's spending without typing anything in.

## What it does

- **Upload statements** – PDF (including password-protected bank PDFs), Excel (`.xlsx`) and CSV.
  PDFs are read whether the bank draws the table with grid lines or not (e.g. HDFC), using the
  column positions of the header row.
  Works with Indian bank statements and UPI app histories (HDFC, ICICI, SBI, Paytm/PhonePe-style
  exports). Upload statements from different accounts together.
- **Automatic categories** – Food & Dining, Groceries, Shopping, Bills & Recharges, Rent,
  Transport & Travel, Entertainment & Subscriptions, Health, Personal Care, Loan EMI,
  Credit Card Payment, Investments, Friends & Family, To a Person, Cash Withdrawal, Income, Other.
- **Your own categories** – add any category you like (see [Make it yours](#make-it-yours)).
- **Unlock PDF** – remove the password from a bank statement PDF and download an unlocked copy
  (done by your own backend, nothing stored), or open iLovePDF's unlock tool instead.
- **Review before saving** – every transaction is shown with its suggested category; fix anything.
- **It remembers your corrections** – change a shop or person's category once, and every future
  upload uses it.
- **No double counting** – transactions you already saved, or that appear in two of the uploaded
  statements, are flagged and left out.
- **History** – each saved upload with its date range, money in / out, spending by category,
  top people & places you paid, and every transaction. Download an Excel report or delete it.
- **Try it without an account** – upload a statement, review it, see the full analysis and download
  the report straight away. Nothing is saved; the analysis stays in your browser tab.
- **Free account for history** – sign up to save each month, keep a history, add your own categories
  and have your corrections remembered. Each person sees only their own data.

## How the categorization works

Each transaction goes through these steps, and the first one that knows the answer wins:

1. **Your saved corrections** – anything you've fixed before.
2. **Built-in rules** – 300+ Indian merchant names and patterns (Swiggy, Zepto, BESCOM, IRCTC,
   Netflix, EMI, ATM withdrawals…).
3. **Person detection** – a payment to someone's name goes to *To a Person*, so you can decide
   whether it was a friend, family, or a small shop.
4. **Optional AI model** – for shops none of the above recognise (details below).
   When it's switched off, those shops are marked *Needs review* and you pick the category once.

Money you receive is marked *Income* unless you've told the app otherwise for that payer.

## The AI model

An optional AI model guesses the category of shop names nothing else recognises. It runs **on your
own computer or server**; nothing is sent to an outside AI service.

| | |
|---|---|
| Model | [`Qwen/Qwen2.5-1.5B-Instruct`](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct) – a 1.5-billion-parameter instruction-tuned language model by the Qwen team (Alibaba) |
| Licence | Apache 2.0 |
| Version used | `989aa7980e4cf806f80c7fef2b1adb7bc71aa306` (pinned in [`backend/txn_classifier.py`](backend/txn_classifier.py)) |
| How it's used | It's given your category list with a short description of each (including categories you add) and a few examples, and must answer with one category name |
| Runs with | PyTorch and Hugging Face Transformers |
| Needs | ~3 GB download the first time, ~4 GB of RAM; about 0.7 s per unknown shop on an Apple M-series Mac |

**Why this model:** on a test of 40 common Indian merchants, the app (rules + this model) got 38 right.
On its own this model scored 33/40, compared with 18/40 for the previous model (a LoRA adapter on Qwen2.5-0.5B)
and 29/40 for Phi-3.5-mini. The model is only asked about shops the rules don't know, and never decides
whether someone is a friend, an ATM withdrawal, an EMI or a card payment; the rules and your corrections do that.

It is **off by default** and isn't used on the hosted (Vercel) version, which is too small for it.
To switch it on locally:

```bash
cd backend
pip install -r requirements-ai.txt
# in backend/.env
ENABLE_AI_MODEL=true
```

## Run it on your own computer

You can clone this project and run it on your own machine. You need **Python 3.10+**,
**Node.js 20.19+ or 22.12+**, and a free **Supabase** database (or a local SQLite file, see step 3).

**1. Get the code**

```bash
git clone https://github.com/MAMTA137/personal-finance-tracker.git
cd personal-finance-tracker
```

**2. Create a free Supabase database and copy its link**

1. Sign up / log in at [supabase.com](https://supabase.com).
2. Create an **organization** (any name; the free plan is fine).
3. Click **New project**: give it a name, set a **database password** (letters and numbers only is
   easiest) and choose the region closest to you. Wait a minute while it's created.
4. In the project, click **Connect** (top of the page) and choose **Transaction pooler**.
5. Copy the connection string and replace `[YOUR-PASSWORD]` with the database password from step 3.
   It looks like:
   `postgresql://postgres.abcdefgh:YOUR_PASSWORD@aws-0-ap-south-1.pooler.supabase.com:6543/postgres`

The app creates its tables automatically the first time it runs.

**3. Set up the backend**

```bash
cd backend
python3 -m venv venv
source venv/bin/activate              # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```

Open `backend/.env` and fill in:

- `DATABASE_URL` – the Supabase link from step 2.
  *(No Supabase? Use `sqlite:///finance_tracker.db` to keep everything in a local file.)*
- `JWT_SECRET_KEY` – any long random text. Generate one with
  `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`

Start it:

```bash
python app.py                         # runs on http://127.0.0.1:5000
```

**4. Set up the frontend** (in a second terminal)

```bash
cd frontend
npm install
cp .env.example .env.development
npm run dev                           # open http://localhost:5173
```

**5. Use it** – on the **Dashboard**, upload your statement, review the categories and see the analysis.
Create an account (top right) to save it; saved months appear under **History**.

## Make it yours

- **Add your own categories** – on the **Dashboard** tab, in the **Categories** box, click
  **+ Add Category** and give it a name, an optional description and a colour (for example
  *Pets*, *Gym*, *Kids' school*). It appears in the category list when you review an upload.
- **Teach it your spending** – when reviewing an upload, change any category; the app remembers
  that shop or person from then on. If you pay the same person every day (say, a tea stall), set
  them once and you're done.
- **Edit the built-in rules** – if you run your own copy, the merchant rules are plain lists in
  [`backend/categorizer.py`](backend/categorizer.py) (`_RULES`), and the built-in category list is
  `CATEGORIES` in the same file. Add your local shops there to have them recognised for everyone.

## Put it online (Vercel + Supabase)

1. Fork or push this repository to your GitHub account.
2. In [Vercel](https://vercel.com), click **Add New → Project** and import the repository.
   Keep the root directory as `./` – [`vercel.json`](vercel.json) builds the frontend and serves the
   backend under `/api`.
3. Add two **Environment Variables**: `DATABASE_URL` (Supabase *Transaction pooler* link) and
   `JWT_SECRET_KEY` (a long random value).
4. Click **Deploy**, open your site and register.

Uploads on Vercel are limited to about 4.5 MB per request; the app warns you before larger uploads.

## Tech stack

| Part | Technology |
|---|---|
| Frontend | React 19, Vite, Tailwind CSS |
| Backend | Python, Flask, Flask-JWT-Extended, SQLAlchemy |
| Database | PostgreSQL (Supabase), or SQLite locally |
| Reading statements | pdfplumber, openpyxl, pypdf |
| Optional AI | PyTorch, Transformers (Qwen2.5-1.5B-Instruct) |
| Hosting | Vercel (website + backend as a Python function) |

## Project structure

```
├── api/index.py             # Vercel entry point for the backend
├── vercel.json              # Vercel build and /api routing
├── requirements.txt         # Backend dependencies (used by Vercel)
├── backend/
│   ├── app.py               # API: login, expenses, upload preview/save, history, reports
│   ├── statement_parser.py  # Reads PDF / Excel / CSV statements
│   ├── categorizer.py       # Categories, merchant rules, person detection, duplicate matching
│   ├── report.py            # Excel report
│   ├── models.py            # Database tables
│   ├── txn_classifier.py    # Optional AI model
│   └── test_*.py            # Tests: python -m unittest test_statement_import
└── frontend/src/components/ # Dashboard, Upload and History screens
```

## Privacy

Your statements are read by your own backend and stored in your own database. No data is sent to
outside AI services. Never commit your `backend/.env` file; it holds your database password.

## Licence

[MIT](LICENSE) – free to use, change and share.
