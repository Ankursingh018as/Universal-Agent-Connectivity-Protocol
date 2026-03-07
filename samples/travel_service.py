"""
Sample UACP Service — Travel / Hotels

A mock travel service that demonstrates multi-service UACP orchestration.
Exposes skills: hotel_search, flight_search

Run:
    uvicorn travel_service:app --port 8003 --reload
"""
import random
import time
from datetime import datetime, timezone

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Any, Literal

SERVICE_ID = "uacp://travel.service.001"
SERVICE_VERSION = "1.0"
SERVICE_SKILLS = ["hotel_search", "flight_search"]
SERVICE_ENDPOINT = "http://localhost:8003"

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

HOTELS = {
    "tokyo": [
        {"name": "Shinjuku Granbell Hotel", "rating": 4.3, "price_per_night": 120, "currency": "USD", "area": "Shinjuku"},
        {"name": "Hotel Gracery Shinjuku", "rating": 4.5, "price_per_night": 150, "currency": "USD", "area": "Shinjuku"},
        {"name": "Park Hyatt Tokyo", "rating": 4.8, "price_per_night": 450, "currency": "USD", "area": "Nishi-Shinjuku"},
        {"name": "Asakusa View Hotel", "rating": 4.1, "price_per_night": 95, "currency": "USD", "area": "Asakusa"},
        {"name": "Cerulean Tower Tokyu", "rating": 4.6, "price_per_night": 280, "currency": "USD", "area": "Shibuya"},
    ],
    "london": [
        {"name": "The Savoy", "rating": 4.7, "price_per_night": 500, "currency": "USD", "area": "Strand"},
        {"name": "Premier Inn London City", "rating": 4.0, "price_per_night": 110, "currency": "USD", "area": "City"},
        {"name": "citizenM Tower of London", "rating": 4.4, "price_per_night": 180, "currency": "USD", "area": "Tower Hill"},
    ],
    "paris": [
        {"name": "Hotel Le Marais", "rating": 4.2, "price_per_night": 160, "currency": "USD", "area": "Le Marais"},
        {"name": "Pullman Paris Tour Eiffel", "rating": 4.5, "price_per_night": 320, "currency": "USD", "area": "Trocadero"},
        {"name": "ibis Paris Montmartre", "rating": 3.8, "price_per_night": 85, "currency": "USD", "area": "Montmartre"},
    ],
    "new york": [
        {"name": "The Standard High Line", "rating": 4.4, "price_per_night": 350, "currency": "USD", "area": "Meatpacking"},
        {"name": "Pod 51", "rating": 4.0, "price_per_night": 130, "currency": "USD", "area": "Midtown"},
        {"name": "The Plaza", "rating": 4.8, "price_per_night": 700, "currency": "USD", "area": "Central Park"},
    ],
    "mumbai": [
        {"name": "Taj Mahal Palace", "rating": 4.9, "price_per_night": 300, "currency": "USD", "area": "Colaba"},
        {"name": "Trident Nariman Point", "rating": 4.5, "price_per_night": 180, "currency": "USD", "area": "Nariman Point"},
    ],
    "sydney": [
        {"name": "Park Hyatt Sydney", "rating": 4.7, "price_per_night": 400, "currency": "USD", "area": "The Rocks"},
        {"name": "QT Sydney", "rating": 4.3, "price_per_night": 200, "currency": "USD", "area": "CBD"},
    ],
}

FLIGHTS = {
    "tokyo": [
        {"airline": "ANA", "flight": "NH101", "departure": "08:00", "arrival": "14:30+1", "price": 850, "class": "Economy"},
        {"airline": "JAL", "flight": "JL005", "departure": "11:00", "arrival": "17:30+1", "price": 920, "class": "Economy"},
        {"airline": "ANA", "flight": "NH109", "departure": "22:00", "arrival": "04:30+2", "price": 780, "class": "Economy"},
        {"airline": "JAL", "flight": "JL001", "departure": "09:30", "arrival": "16:00+1", "price": 2400, "class": "Business"},
    ],
    "london": [
        {"airline": "British Airways", "flight": "BA178", "departure": "10:00", "arrival": "22:30", "price": 650, "class": "Economy"},
        {"airline": "Virgin Atlantic", "flight": "VS4", "departure": "14:00", "arrival": "02:30+1", "price": 720, "class": "Economy"},
    ],
    "paris": [
        {"airline": "Air France", "flight": "AF23", "departure": "18:00", "arrival": "07:30+1", "price": 580, "class": "Economy"},
        {"airline": "Delta", "flight": "DL264", "departure": "22:00", "arrival": "11:30+1", "price": 620, "class": "Economy"},
    ],
    "new york": [
        {"airline": "Delta", "flight": "DL100", "departure": "07:00", "arrival": "10:30", "price": 320, "class": "Economy"},
        {"airline": "JetBlue", "flight": "B6501", "departure": "12:00", "arrival": "15:30", "price": 180, "class": "Economy"},
    ],
    "mumbai": [
        {"airline": "Air India", "flight": "AI144", "departure": "01:30", "arrival": "03:00+1", "price": 750, "class": "Economy"},
    ],
    "sydney": [
        {"airline": "Qantas", "flight": "QF12", "departure": "21:00", "arrival": "06:30+2", "price": 1100, "class": "Economy"},
    ],
}

# ---------------------------------------------------------------------------
# Handlers
# ---------------------------------------------------------------------------

def handle_hotel_search(input: dict[str, Any]) -> tuple[str, dict[str, Any], str | None]:
    city = input.get("city", "").strip().lower()
    if not city:
        return "error", {}, "Missing required parameter: 'city'"

    hotels = HOTELS.get(city)
    if hotels is None:
        return "error", {}, f"No hotel data for '{city}'. Available: {list(HOTELS.keys())}"

    max_price = input.get("max_price")
    min_rating = input.get("min_rating")
    results = hotels
    if max_price is not None:
        results = [h for h in results if h["price_per_night"] <= float(max_price)]
    if min_rating is not None:
        results = [h for h in results if h["rating"] >= float(min_rating)]

    return "success", {
        "city": city.title(),
        "hotels_found": len(results),
        "hotels": results,
    }, None


def handle_flight_search(input: dict[str, Any]) -> tuple[str, dict[str, Any], str | None]:
    destination = input.get("destination", "").strip().lower()
    if not destination:
        return "error", {}, "Missing required parameter: 'destination'"

    flights = FLIGHTS.get(destination)
    if flights is None:
        return "error", {}, f"No flight data for '{destination}'. Available: {list(FLIGHTS.keys())}"

    max_price = input.get("max_price")
    flight_class = input.get("class", "").lower()
    results = flights
    if max_price is not None:
        results = [f for f in results if f["price"] <= float(max_price)]
    if flight_class:
        results = [f for f in results if f["class"].lower() == flight_class]

    return "success", {
        "destination": destination.title(),
        "flights_found": len(results),
        "flights": results,
    }, None


HANDLERS = {
    "hotel_search": handle_hotel_search,
    "flight_search": handle_flight_search,
}

# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(title="UACP Travel Service", version=SERVICE_VERSION)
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
