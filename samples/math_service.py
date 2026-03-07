"""
Sample UACP Service — Math / Calculator

A utility service demonstrating UACP with computational skills.
Exposes skills: calculate, convert_units

Run:
    uvicorn math_service:app --port 8002 --reload
"""
import math
import time
from datetime import datetime, timezone

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Any, Literal

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

SERVICE_ID = "uacp://math.service.001"
SERVICE_VERSION = "1.0"
SERVICE_SKILLS = ["calculate", "convert_units"]
SERVICE_ENDPOINT = "http://localhost:8002"

# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

class CapabilityResponse(BaseModel):
    id: str
    skills: list[str]
    version: str
    protocol: Literal["uacp"] = "uacp"

class TaskRequest(BaseModel):
    task: str
    input: dict[str, Any] = Field(default_factory=dict)

class TaskResponse(BaseModel):
    status: Literal["success", "error", "pending"]
    result: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None

class VerifyResponse(BaseModel):
    verified: bool
    identity: str
    timestamp: str
    message: str

# ---------------------------------------------------------------------------
# Safe expression evaluator (no exec/eval)
# ---------------------------------------------------------------------------

SAFE_OPS = {
    "+": lambda a, b: a + b,
    "-": lambda a, b: a - b,
    "*": lambda a, b: a * b,
    "/": lambda a, b: a / b if b != 0 else float("inf"),
    "**": lambda a, b: a ** b,
    "sqrt": lambda a, _: math.sqrt(a),
}

def handle_calculate(input: dict[str, Any]) -> tuple[str, dict[str, Any], str | None]:
    op = input.get("operation", "").strip()
    a = input.get("a")
    b = input.get("b", 0)
    if op not in SAFE_OPS:
        return "error", {}, f"Unknown operation '{op}'. Supported: {list(SAFE_OPS.keys())}"
    if a is None:
        return "error", {}, "Missing required parameter: 'a'"
    try:
        a, b = float(a), float(b)
        result = SAFE_OPS[op](a, b)
        return "success", {"operation": op, "a": a, "b": b, "result": result}, None
    except Exception as exc:
        return "error", {}, f"Calculation error: {exc}"


# ---------------------------------------------------------------------------
# Unit converter
# ---------------------------------------------------------------------------

CONVERSIONS = {
    ("celsius", "fahrenheit"): lambda v: v * 9 / 5 + 32,
    ("fahrenheit", "celsius"): lambda v: (v - 32) * 5 / 9,
    ("km", "miles"):           lambda v: v * 0.621371,
    ("miles", "km"):           lambda v: v / 0.621371,
    ("kg", "lbs"):             lambda v: v * 2.20462,
    ("lbs", "kg"):             lambda v: v / 2.20462,
    ("meters", "feet"):        lambda v: v * 3.28084,
    ("feet", "meters"):        lambda v: v / 3.28084,
}

def handle_convert_units(input: dict[str, Any]) -> tuple[str, dict[str, Any], str | None]:
    value = input.get("value")
    from_unit = (input.get("from") or input.get("from_unit") or "").strip().lower()
    to_unit = (input.get("to") or input.get("to_unit") or "").strip().lower()
    if value is None:
        return "error", {}, "Missing required parameter: 'value'"
    if not from_unit or not to_unit:
        return "error", {}, "Missing 'from' and/or 'to' unit parameters"
    converter = CONVERSIONS.get((from_unit, to_unit))
    if converter is None:
        pairs = [f"{a}→{b}" for a, b in CONVERSIONS]
        return "error", {}, f"Unsupported conversion: {from_unit}→{to_unit}. Supported: {pairs}"
    try:
        result = converter(float(value))
        return "success", {"value": float(value), "from": from_unit, "to": to_unit, "result": round(result, 4)}, None
    except Exception as exc:
        return "error", {}, f"Conversion error: {exc}"


HANDLERS = {
    "calculate": handle_calculate,
    "convert_units": handle_convert_units,
}

# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(title="UACP Math Service", version=SERVICE_VERSION)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

_start = time.time()

@app.get("/", tags=["health"])
def root():
    return {"node": SERVICE_ID, "protocol": "uacp", "status": "online", "uptime_seconds": round(time.time() - _start, 2)}

@app.get("/.uacp/meta", response_model=CapabilityResponse, tags=["uacp"])
def meta():
    return CapabilityResponse(id=SERVICE_ID, skills=SERVICE_SKILLS, version=SERVICE_VERSION)

@app.post("/uacp/task", response_model=TaskResponse, tags=["uacp"])
def task(req: TaskRequest):
    handler = HANDLERS.get(req.task)
    if handler is None:
        return TaskResponse(status="error", error=f"Unknown skill '{req.task}'. Available: {SERVICE_SKILLS}")
    status, result, error = handler(req.input)
    return TaskResponse(status=status, result=result, error=error)

@app.get("/uacp/verify", response_model=VerifyResponse, tags=["uacp"])
def verify(identity: str = Query(...)):
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if identity == SERVICE_ID:
        return VerifyResponse(verified=True, identity=identity, timestamp=ts, message="Identity matches this node.")
    return VerifyResponse(verified=False, identity=identity, timestamp=ts, message="Unknown identity.")
