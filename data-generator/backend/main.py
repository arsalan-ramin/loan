import base64
import binascii
import json
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from generator import generate, parse_template, to_csv

app = FastAPI(title="Template-driven Synthetic Data Generator")


class GenerateRequest(BaseModel):
    filename: str
    content: str = Field(description="Text template or base64-encoded Excel workbook")
    content_encoding: Literal["text", "base64"] = "text"
    instructions: str = ""
    rows: int | None = Field(None, ge=1, le=100_000)
    seed: int | None = None
    format: Literal["json", "csv"] = "json"


def _run(req):
    try:
        content = req.content
        if req.content_encoding == "base64":
            content = base64.b64decode(content, validate=True)
        return generate(parse_template(req.filename, content), req.instructions, req.rows, req.seed)
    except (ValueError, binascii.Error) as e:
        raise HTTPException(400, str(e))


@app.post("/api/generate")
def api_generate(req: GenerateRequest):
    """Preview: returns rows, inferred column types, and which instructions were applied/ignored."""
    return _run(req)


@app.post("/api/export")
def export(req: GenerateRequest):
    res = _run(req)
    if req.format == "json":
        return Response(json.dumps(res["rows"], indent=2), media_type="application/json",
                        headers={"Content-Disposition": 'attachment; filename="synthetic.json"'})
    return Response(to_csv(res["rows"], [c["name"] for c in res["columns"]]), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="synthetic.csv"'})
