import pytest
from fastapi.testclient import TestClient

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
