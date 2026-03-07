"""
Sample UACP Service — Weather

A mock weather service that demonstrates a real-world UACP node.
Exposes skills: forecast, temperature_lookup

Run:
    uvicorn weather_service:app --port 8001 --reload
"""
import random
import time
from datetime import datetime, timezone

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Any, Literal

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

SERVICE_ID = "uacp://weather.service.001"
SERVICE_VERSION = "1.0"
SERVICE_SKILLS = ["forecast", "temperature_lookup"]
SERVICE_ENDPOINT = "http://localhost:8001"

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
# Mock data
# ---------------------------------------------------------------------------

WEATHER_DATA = {
    "tokyo":     {"temperature": "22°C", "condition": "clear",         "humidity": "55%"},
    "london":    {"temperature": "14°C", "condition": "partly cloudy", "humidity": "72%"},
    "new york":  {"temperature": "18°C", "condition": "sunny",         "humidity": "60%"},
    "paris":     {"temperature": "16°C", "condition": "overcast",      "humidity": "68%"},
    "mumbai":    {"temperature": "32°C", "condition": "humid",         "humidity": "85%"},
    "sydney":    {"temperature": "25°C", "condition": "clear",         "humidity": "50%"},
    "jaipur":    {"temperature": "35°C", "condition": "sunny",         "humidity": "30%"},
    "berlin":    {"temperature": "12°C", "condition": "rainy",         "humidity": "80%"},
}

# ---------------------------------------------------------------------------
# Skill handlers
# ---------------------------------------------------------------------------

def handle_forecast(input: dict[str, Any]) -> tuple[str, dict[str, Any], str | None]:
    city = input.get("city", "").strip().lower()
    if not city:
        return "error", {}, "Missing required parameter: 'city'"
    data = WEATHER_DATA.get(city)
    if data is None:
        return "error", {}, f"No forecast data available for '{city}'. Known cities: {list(WEATHER_DATA.keys())}"
    return "success", {
        "city": city.title(),
        "forecast": data["condition"],
        "temperature": data["temperature"],
        "humidity": data["humidity"],
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }, None


def handle_temperature_lookup(input: dict[str, Any]) -> tuple[str, dict[str, Any], str | None]:
    city = input.get("city", "").strip().lower()
    if not city:
        return "error", {}, "Missing required parameter: 'city'"
    data = WEATHER_DATA.get(city)
    if data is None:
        return "error", {}, f"No temperature data for '{city}'"
    return "success", {"city": city.title(), "temperature": data["temperature"]}, None


HANDLERS = {
    "forecast": handle_forecast,
    "temperature_lookup": handle_temperature_lookup,
}

# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(title="UACP Weather Service", version=SERVICE_VERSION)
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
