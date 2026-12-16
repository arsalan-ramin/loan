# Template-Driven Synthetic Data Generator (v0)

Upload a template, type instructions, get fabricated sample data (CSV/JSON). Domain-agnostic.
Python (FastAPI + [Faker](https://faker.readthedocs.io), MIT) backend; dependency-free Node frontend.
No real data is used.

## Setup
```
cd backend
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --port 8000
```
Second terminal (Node 18+):
```
cd frontend
npm start        # http://localhost:3000 (BACKEND_URL overrides http://127.0.0.1:8000)
```

## Template
- CSV/TSV: header row plus optional sample rows. JSON: an object, an array of objects, or JSON Lines.
- Excel (`.xlsx`): the first worksheet is used, with unique column names in the first row and optional
  sample rows below. Formula and error cells are not supported. Legacy `.xls` files must be saved as `.xlsx`.
- Types are inferred from column names (email, phone, name, address, city, uuid...) and sample values
  (int, float, bool, date, datetime, category, ID-like patterns such as `AB-123`, sequential `*_id`).
- Without sample values, names are the only hint; otherwise plain words are generated. More sample rows = better fidelity.

## Instructions (plain text, one rule per sentence/line/`;`)
Rule-based parser, not an LLM. Columns are matched by name. Supported:
- `200 rows` / `generate 200` · `seed 7`
- `amount between 100 and 5000` · `created between 2024-01-01 and 2024-12-31`
- `status one of active, closed, pending`
- `email unique`
- `5% blank phone` (also null/empty/missing)

The UI lists which instructions were applied and which were not understood.

## API
`POST /api/generate` (preview) and `POST /api/export` with JSON
`{"filename":"t.csv","content":"<template text>","instructions":"...","rows":50,"seed":42,"format":"csv|json"}`.
For `.xlsx`, set `content` to the base64-encoded workbook bytes and `content_encoding` to `base64`.
Exports remain CSV or JSON.
Python: `from generator import parse_template, generate`.
Same template, instructions and seed give identical output.

## Limitations
Columns are generated independently (no cross-column relationships or foreign keys yet); instruction
language is limited to the rules above; distributions are uniform. Not for anonymizing production data.
Tests: `cd backend && pytest`.
