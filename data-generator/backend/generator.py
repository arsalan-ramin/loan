"""Template-driven synthetic data generator.

A CSV, JSON, or Excel template defines the columns.
Column types are inferred from names and sample values; plain-language instructions refine them.
All output is fabricated.
"""
import csv
import io
import json
import random
import re
import string
import uuid
from datetime import date, datetime, timedelta
from zipfile import BadZipFile

from faker import Faker
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

NAME_HINTS = [
    (r"e-?mail", "email"), (r"phone|mobile|fax", "phone"), (r"first.?name|given.?name", "first_name"),
    (r"last.?name|surname|family.?name", "last_name"), (r"(full.?)?name$", "name"), (r"address|street", "address"),
    (r"city|town", "city"), (r"state|province", "state"), (r"zip|postal", "zip"), (r"country", "country"),
    (r"company|employer|organi[sz]ation", "company"), (r"uuid|guid", "uuid"), (r"url|website", "url"),
    (r"iban", "iban"), (r"job|title|occupation", "job"),
]
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ISO_DATETIME = re.compile(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2})?")


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def parse_template(filename, content):
    """Infer columns from a text template or the bytes of an XLSX workbook."""
    if filename.lower().endswith(".xlsx"):
        if not isinstance(content, bytes):
            raise ValueError("Excel templates must be supplied as workbook bytes")
        return _parse_excel(content)
    if not isinstance(content, str):
        raise ValueError("Text templates must be supplied as text")
    content = content.lstrip("\ufeff")
    if filename.lower().endswith((".json", ".jsonl", ".ndjson")) or content.lstrip()[:1] in "[{":
        data = _load_json(content)
        names = list(dict.fromkeys(k for r in data for k in r))
        rows = [{k: r.get(k) for k in names} for r in data]
    else:
        delimiter = "\t" if filename.lower().endswith(".tsv") else ","
        reader = csv.DictReader(io.StringIO(content), delimiter=delimiter)
        names = [n for n in (reader.fieldnames or []) if n]
        if not names:
            raise ValueError("CSV template needs a header row")
        rows = list(reader)
    return [infer_column(n, [r.get(n) for r in rows]) for n in names]


def _parse_excel(content):
    try:
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=False)
    except (BadZipFile, InvalidFileException, OSError, ValueError, KeyError) as exc:
        raise ValueError("Invalid or unsupported Excel workbook") from exc
    try:
        sheet = workbook.worksheets[0]
        rows = sheet.iter_rows()
        header = next(rows, ())
        names = [str(cell.value).strip() if cell.value is not None else "" for cell in header]
        while names and not names[-1]:
            names.pop()
        if not names or any(not name for name in names) or len(names) != len(set(names)):
            raise ValueError("Excel first row must contain unique, non-empty column names")
        values = [[] for _ in names]
        for row in rows:
            cells = row[:len(names)]
            if all(cell.value is None for cell in cells):
                continue
            for index, cell in enumerate(cells):
                if cell.data_type in ("f", "e"):
                    raise ValueError("Excel templates cannot contain formula or error cells")
                value = cell.value
                if isinstance(value, datetime):
                    value = value.date().isoformat() if value.time() == datetime.min.time() else value.isoformat()
                elif isinstance(value, date):
                    value = value.isoformat()
                values[index].append(value)
        return [infer_column(name, values[index]) for index, name in enumerate(names)]
    finally:
        workbook.close()


def _load_json(content):
    """Accept an array of objects, a single object, an object wrapping one array, or JSON Lines."""
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        try:
            data = [json.loads(line) for line in content.splitlines() if line.strip()]
        except json.JSONDecodeError:
            raise ValueError("Invalid JSON template")
    if isinstance(data, dict):
        lists = [v for v in data.values() if isinstance(v, list) and v and all(isinstance(r, dict) for r in v)]
        data = lists[0] if len(lists) == 1 else [data]
    if not isinstance(data, list) or not data or not all(isinstance(r, dict) for r in data):
        raise ValueError("JSON template must be an array of objects")
    return [{k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in r.items()} for r in data]


def _num(v):
    if isinstance(v, bool):
        raise ValueError
    return float(v)


def infer_column(name, raw):
    values = [v for v in raw if v not in (None, "")]
    col = {"name": name, "values": values, "type": "string", "unique": False, "blank_rate": 0.0,
           "min": None, "max": None, "choices": None}
    if len(raw) > len(values):
        col["blank_rate"] = round(1 - len(values) / len(raw), 3)
    texts = [str(v) for v in values]
    if values and all(isinstance(v, bool) or str(v).lower() in ("true", "false") for v in values):
        col["type"] = "bool"
        return col
    try:
        nums = [_num(v) for v in values]
        if values:
            is_int = all(float(n).is_integer() and "." not in str(v) for n, v in zip(nums, values))
            col.update(type="int" if is_int else "float", min=min(nums), max=max(nums))
            col["decimals"] = max((len(t.split(".")[1]) for t in texts if "." in t), default=2)
            if is_int and re.search(r"(^|\s)id$", norm(name)) and len(set(nums)) == len(nums):
                col["type"] = "sequence"
            return col
    except (ValueError, TypeError):
        pass
    if texts and all(ISO_DATE.match(t) for t in texts):
        ds = [date.fromisoformat(t) for t in texts]
        col.update(type="date", min=min(ds), max=max(ds))
        return col
    if texts and all(ISO_DATETIME.match(t) for t in texts):
        ds = [datetime.fromisoformat(t.replace("Z", "")) for t in texts]
        col.update(type="datetime", min=min(ds), max=max(ds))
        return col
    for pattern, kind in NAME_HINTS:
        if re.search(pattern, norm(name)):
            col["type"] = kind
            return col
    if len(texts) >= 4 and len(set(texts)) <= max(2, len(texts) // 3):
        col.update(type="category", choices=sorted(set(texts)))
    elif texts:
        col["type"] = "pattern"
    else:
        col["type"] = "word"
    return col


def apply_instructions(columns, text):
    """Parse plain-language instructions. Returns (options, applied, ignored)."""
    opts, applied, ignored = {"rows": None, "seed": None}, [], []
    by_name = sorted(columns, key=lambda c: -len(norm(c["name"])))
    for seg in filter(None, (s.strip().removesuffix(".") for s in re.split(r"[\n;]|\.\s", text or ""))):
        low, done = seg.lower(), False
        if m := re.search(r"seed\s*[=:]?\s*(\d+)", low):
            opts["seed"], done = int(m[1]), True
        if m := re.search(r"(\d[\d,]*)\s*(?:rows|records|entries|samples|lines)", low) or re.search(r"generate\s+(\d[\d,]*)", low):
            opts["rows"], done = int(m[1].replace(",", "")), True
        col = next((c for c in by_name if re.search(rf"(?<![a-z0-9]){re.escape(norm(c['name']))}(?![a-z0-9])", norm(seg))), None)
        if col:
            done |= _column_rule(col, seg, low)
        (applied if done else ignored).append(seg)
    return opts, applied, ignored


def _column_rule(col, seg, low):
    hit = False
    if m := re.search(r"between\s+(\d{4}-\d\d-\d\d)\s+and\s+(\d{4}-\d\d-\d\d)", low):
        cast = date.fromisoformat if col["type"] == "date" else datetime.fromisoformat
        col["type"] = col["type"] if col["type"] in ("date", "datetime") else "date"
        col["min"], col["max"], hit = cast(m[1]), cast(m[2]), True
    elif m := re.search(r"between\s+(-?\d+(?:\.\d+)?)\s+and\s+(-?\d+(?:\.\d+)?)", low):
        col["min"], col["max"], hit = float(m[1]), float(m[2]), True
        if col["type"] not in ("int", "float"):
            col["type"] = "float" if "." in m[0] else "int"
    elif m := re.search(r"(?:one of|either|values?|from|choices?)\s*[:\-]?\s*(.+)$", seg, re.I):
        items = [i.strip(" '\"") for i in re.split(r",|\bor\b|\band\b", m[1]) if i.strip()]
        if len(items) > 1:
            col["type"], col["choices"], hit = "category", items, True
    if "unique" in low:
        col["unique"], hit = True, True
    if m := re.search(r"(\d+(?:\.\d+)?)\s*%\s*(?:blank|null|empty|missing)", low):
        col["blank_rate"], hit = float(m[1]) / 100, True
    return hit


def _mask(rng, sample):
    return "".join(rng.choice(string.digits) if c.isdigit() else rng.choice(string.ascii_uppercase if c.isupper() else string.ascii_lowercase) if c.isalpha() else c for c in sample)


def _make(col, i, rng, fake):
    t = col["type"]
    if t == "sequence":
        return int(col["min"]) + i
    if t == "int":
        lo, hi = int(col["min"]), int(col["max"])
        return rng.randint(lo, hi) if hi > lo else lo
    if t == "float":
        return round(rng.uniform(col["min"], col["max"]), col.get("decimals", 2))
    if t == "bool":
        return rng.choice([True, False])
    if t in ("date", "datetime"):
        lo, hi = col["min"], col["max"]
        if lo == hi:
            lo = lo - timedelta(days=365)
        v = lo + (hi - lo) * rng.random()
        return v.isoformat() if t == "date" else v.replace(microsecond=0).isoformat()
    if t == "category":
        return rng.choice(col["choices"])
    if t == "pattern":
        return _mask(rng, str(rng.choice(col["values"])))
    if t == "uuid":
        return str(uuid.UUID(int=rng.getrandbits(128)))
    if t == "word":
        return fake.word()
    return {"email": fake.email, "phone": fake.phone_number, "first_name": fake.first_name, "last_name": fake.last_name,
            "name": fake.name, "address": lambda: fake.address().replace("\n", ", "), "city": fake.city, "state": fake.state,
            "zip": fake.postcode, "country": fake.country, "company": fake.company, "url": fake.url, "iban": fake.iban,
            "job": fake.job}[t]()


def generate(columns, instructions="", rows=None, seed=None):
    opts, applied, ignored = apply_instructions(columns, instructions)
    n = opts["rows"] or rows or 100
    seed = opts["seed"] if opts["seed"] is not None else (seed if seed is not None else 42)
    if not 1 <= n <= 100_000:
        raise ValueError("rows must be between 1 and 100000")
    rng, fake = random.Random(seed), Faker("en_US")
    fake.seed_instance(seed)
    out = [{} for _ in range(n)]
    for col in columns:
        seen = set()
        for i, row in enumerate(out):
            if col["blank_rate"] and rng.random() < col["blank_rate"]:
                row[col["name"]] = ""
                continue
            for attempt in range(50):
                v = _make(col, i, rng, fake)
                if not col["unique"] or v not in seen:
                    break
            else:
                raise ValueError(f"cannot generate {n} unique values for '{col['name']}'")
            seen.add(v)
            row[col["name"]] = v
    return {"rows": out, "seed": seed, "applied": applied, "ignored": ignored,
            "columns": [{"name": c["name"], "type": c["type"]} for c in columns]}


def to_csv(rows, names):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=names)
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()
