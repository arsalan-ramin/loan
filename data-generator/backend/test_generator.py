import base64
import io
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from generator import generate, parse_template
from main import app

CSV = """id,first_name,email,status,amount,created
1,Ann,a@x.com,open,10.50,2024-01-01
2,Bob,b@x.com,open,20.00,2024-02-01
3,Cy,c@x.com,closed,30.25,2024-03-01
4,Di,d@x.com,closed,15.75,2024-04-01
5,Ed,e@x.com,open,12.00,2024-05-01
"""


def cols():
    return parse_template("t.csv", CSV)


def test_types_inferred():
    assert {c["name"]: c["type"] for c in cols()} == {
        "id": "sequence", "first_name": "first_name", "email": "email",
        "status": "category", "amount": "float", "created": "date"}


def test_instructions_applied_and_reproducible():
    ins = "Generate 50 rows. amount between 100 and 200; status one of new, review, done. email unique, seed 7"
    a, b = generate(cols(), ins), generate(cols(), ins)
    assert a == b and len(a["rows"]) == 50 and not a["ignored"]
    assert all(100 <= r["amount"] <= 200 and r["status"] in ("new", "review", "done") for r in a["rows"])
    assert len({r["email"] for r in a["rows"]}) == 50


def test_documented_instruction_examples():
    template = "amount,status,created,email,phone\n1,active,2024-01-01,a@example.com,123\n2,closed,2024-12-31,b@example.com,456\n"
    instructions = "\n".join([
        "Generate 200 rows", "amount between 100 and 5000",
        "status one of active, closed, pending.", "created between 2024-01-01 and 2024-12-31",
        "email unique", "5% blank phone", "seed 7",
    ])
    result = generate(parse_template("template.csv", template), instructions)
    assert len(result["rows"]) == 200 and result["seed"] == 7
    assert len(result["applied"]) == 7 and not result["ignored"]
    assert all(100 <= row["amount"] <= 5000 for row in result["rows"])
    assert {row["status"] for row in result["rows"]} == {"active", "closed", "pending"}
    assert len({row["email"] for row in result["rows"]}) == 200
    assert any(row["phone"] == "" for row in result["rows"])


def test_json_template_and_bad_input():
    c = parse_template("t.json", '[{"sku":"AB-123","qty":5},{"sku":"CD-456","qty":9}]')
    assert [x["type"] for x in c] == ["pattern", "int"]
    with pytest.raises(ValueError):
        parse_template("t.csv", "")


def test_json_variants():
    wrapped = parse_template("t.json", '{"items":[{"a":1},{"a":2}]}')
    lines = parse_template("t.jsonl", '{"a":1}\n{"a":2}\n')
    assert [c["name"] for c in wrapped] == [c["name"] for c in lines] == ["a"]


def test_api():
    client = TestClient(app)
    body = {"filename": "t.csv", "content": CSV, "instructions": "20 rows", "format": "csv"}
    assert client.post("/api/export", json=body).text.count("\n") == 21
    assert client.post("/api/generate", json={**body, "content": ""}).status_code == 400


def workbook_bytes(rows):
    workbook = Workbook()
    for row in rows:
        workbook.active.append(row)
    workbook.create_sheet("Other").append(["ignored"])
    output = io.BytesIO()
    workbook.save(output)
    workbook.close()
    return output.getvalue()


def test_excel_template_preview_and_exports():
    workbook = workbook_bytes([
        ["id", "email", "created", "amount"],
        [1, "a@example.com", datetime(2024, 1, 1), 10.5],
        [2, "b@example.com", datetime(2024, 2, 1), 20.5],
    ])
    body = {"filename": "template.xlsx", "content": base64.b64encode(workbook).decode(),
            "content_encoding": "base64", "rows": 3, "seed": 7}
    client = TestClient(app)
    preview = client.post("/api/generate", json=body)
    assert preview.status_code == 200
    data = preview.json()
    assert [(col["name"], col["type"]) for col in data["columns"]] == [
        ("id", "sequence"), ("email", "email"), ("created", "date"), ("amount", "float")]
    assert len(data["rows"]) == 3
    assert client.post("/api/export", json={**body, "format": "json"}).json() == data["rows"]
    csv_response = client.post("/api/export", json={**body, "format": "csv"})
    assert csv_response.status_code == 200
    assert csv_response.text.splitlines()[0] == "id,email,created,amount"


@pytest.mark.parametrize("workbook", [
    b"not a workbook",
    workbook_bytes([["id", "", "email"], [1, "", "a@example.com"]]),
    workbook_bytes([["id", "id"], [1, 2]]),
    workbook_bytes([["id"], ["=1+1"]]),
])
def test_invalid_excel_returns_bad_request(workbook):
    body = {"filename": "template.xlsx", "content": base64.b64encode(workbook).decode(),
            "content_encoding": "base64"}
    assert TestClient(app).post("/api/generate", json=body).status_code == 400
