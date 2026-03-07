"""
Sample UACP Service — Currency Exchange

A mock currency service for multi-service orchestration demos.
Exposes skills: currency_convert, exchange_rate

Run:
    uvicorn currency_service:app --port 8004 --reload
"""
import time
from datetime import datetime, timezone

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Any, Literal

SERVICE_ID = "uacp://currency.service.001"
SERVICE_VERSION = "1.0"
SERVICE_SKILLS = ["currency_convert", "exchange_rate"]
SERVICE_ENDPOINT = "http://localhost:8004"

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
# Mock exchange rates (base: USD)
# ---------------------------------------------------------------------------

RATES_TO_USD = {
    "USD": 1.0,
    "EUR": 0.92,
    "GBP": 0.79,
    "JPY": 149.50,
    "INR": 83.40,
    "AUD": 1.53,
    "CAD": 1.36,
    "CHF": 0.88,
    "CNY": 7.24,
    "KRW": 1320.0,
    "SGD": 1.34,
    "THB": 35.20,
    "MXN": 17.15,
    "BRL": 4.97,
}

def _convert(amount: float, from_curr: str, to_curr: str) -> float | None:
    from_rate = RATES_TO_USD.get(from_curr.upper())
    to_rate = RATES_TO_USD.get(to_curr.upper())
    if from_rate is None or to_rate is None:
        return None
    usd_amount = amount / from_rate
    return round(usd_amount * to_rate, 2)

# ---------------------------------------------------------------------------
# Handlers
# ---------------------------------------------------------------------------

def handle_currency_convert(input: dict[str, Any]) -> tuple[str, dict[str, Any], str | None]:
    amount = input.get("amount")
    from_curr = input.get("from", input.get("from_currency", "")).strip().upper()
    to_curr = input.get("to", input.get("to_currency", "")).strip().upper()

    if amount is None:
        return "error", {}, "Missing required parameter: 'amount'"
    if not from_curr or not to_curr:
        return "error", {}, "Missing 'from'/'from_currency' and/or 'to'/'to_currency' parameters"

    result = _convert(float(amount), from_curr, to_curr)
    if result is None:
        supported = list(RATES_TO_USD.keys())
        return "error", {}, f"Unsupported currency. Supported: {supported}"

    return "success", {
        "amount": float(amount),
        "from": from_curr,
        "to": to_curr,
        "converted_amount": result,
        "rate": round(result / float(amount), 4) if float(amount) != 0 else 0,
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }, None


def handle_exchange_rate(input: dict[str, Any]) -> tuple[str, dict[str, Any], str | None]:
    base = input.get("base", input.get("currency", "USD")).strip().upper()

    if base not in RATES_TO_USD:
        return "error", {}, f"Unknown currency '{base}'. Supported: {list(RATES_TO_USD.keys())}"

    base_to_usd = RATES_TO_USD[base]
    rates = {}
    for curr, rate in RATES_TO_USD.items():
        if curr != base:
            rates[curr] = round(rate / base_to_usd, 4)

    return "success", {
        "base": base,
        "rates": rates,
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }, None


HANDLERS = {
    "currency_convert": handle_currency_convert,
    "exchange_rate": handle_exchange_rate,
}

# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(title="UACP Currency Service", version=SERVICE_VERSION)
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
