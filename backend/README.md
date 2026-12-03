# Personal Finance Tracker – backend API

Flask API that reads bank / UPI statements (PDF, Excel, CSV), categorizes each
transaction (saved corrections → built-in rules → person detection → optional
local AI model), and keeps each user's upload history.

## Configuration

All settings come from environment variables; see [`.env.example`](.env.example).

## Run locally

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt        # add the AI model: pip install -r requirements-ai.txt
cp .env.example .env                   # then fill it in
python app.py
```

Tests: `python -m unittest test_statement_import`

## Deployed on Vercel

`/api/index.py` (project root) serves this app as a Vercel Python function, and
`/vercel.json` routes `/api/...` to it. Vercel installs the root `requirements.txt`
(no AI libraries), so the AI model is off there.

## Optional AI model

[`Qwen/Qwen2.5-1.5B-Instruct`](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct) (Apache-2.0), pinned to the
commit in `txn_classifier.py`. It picks one of the user's categories for shops the rules don't recognise.
Needs ~4 GB RAM. Enable with `ENABLE_AI_MODEL=true` after installing `requirements-ai.txt`.
