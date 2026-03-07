"""
Sample UACP Service — Places & Attractions

A mock places/tourism service for multi-service orchestration demos.
Exposes skills: attractions, local_tips

Run:
    uvicorn places_service:app --port 8005 --reload
"""
import time
from datetime import datetime, timezone

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Any, Literal

SERVICE_ID = "uacp://places.service.001"
SERVICE_VERSION = "1.0"
SERVICE_SKILLS = ["attractions", "local_tips"]
SERVICE_ENDPOINT = "http://localhost:8005"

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

ATTRACTIONS = {
    "tokyo": [
        {"name": "Senso-ji Temple", "category": "Cultural", "rating": 4.6, "area": "Asakusa", "visit_hours": "6:00-17:00", "entry_fee": "Free"},
        {"name": "Tokyo Skytree", "category": "Landmark", "rating": 4.4, "area": "Sumida", "visit_hours": "10:00-21:00", "entry_fee": "¥2100"},
        {"name": "Meiji Shrine", "category": "Cultural", "rating": 4.7, "area": "Shibuya", "visit_hours": "Sunrise-Sunset", "entry_fee": "Free"},
        {"name": "Shibuya Crossing", "category": "Landmark", "rating": 4.5, "area": "Shibuya", "visit_hours": "24/7", "entry_fee": "Free"},
        {"name": "Tsukiji Outer Market", "category": "Food", "rating": 4.3, "area": "Chuo", "visit_hours": "5:00-14:00", "entry_fee": "Free"},
        {"name": "Akihabara Electric Town", "category": "Shopping", "rating": 4.2, "area": "Akihabara", "visit_hours": "10:00-22:00", "entry_fee": "Free"},
        {"name": "Imperial Palace Gardens", "category": "Nature", "rating": 4.4, "area": "Chiyoda", "visit_hours": "9:00-16:30", "entry_fee": "Free"},
        {"name": "teamLab Borderless", "category": "Art", "rating": 4.8, "area": "Odaiba", "visit_hours": "10:00-19:00", "entry_fee": "¥3800"},
    ],
    "london": [
        {"name": "Tower of London", "category": "Historical", "rating": 4.6, "area": "Tower Hill", "visit_hours": "9:00-17:30", "entry_fee": "£29.90"},
        {"name": "British Museum", "category": "Museum", "rating": 4.7, "area": "Bloomsbury", "visit_hours": "10:00-17:00", "entry_fee": "Free"},
        {"name": "Buckingham Palace", "category": "Landmark", "rating": 4.5, "area": "Westminster", "visit_hours": "9:30-19:30", "entry_fee": "£30"},
        {"name": "Hyde Park", "category": "Nature", "rating": 4.6, "area": "Westminster", "visit_hours": "5:00-24:00", "entry_fee": "Free"},
    ],
    "paris": [
        {"name": "Eiffel Tower", "category": "Landmark", "rating": 4.7, "area": "Champ de Mars", "visit_hours": "9:00-00:45", "entry_fee": "€26.80"},
        {"name": "Louvre Museum", "category": "Museum", "rating": 4.8, "area": "1st arrondissement", "visit_hours": "9:00-18:00", "entry_fee": "€17"},
        {"name": "Notre-Dame Cathedral", "category": "Cultural", "rating": 4.7, "area": "Île de la Cité", "visit_hours": "External only", "entry_fee": "Free"},
    ],
    "new york": [
        {"name": "Statue of Liberty", "category": "Landmark", "rating": 4.7, "area": "Liberty Island", "visit_hours": "9:30-15:30", "entry_fee": "$24"},
        {"name": "Central Park", "category": "Nature", "rating": 4.8, "area": "Manhattan", "visit_hours": "6:00-1:00", "entry_fee": "Free"},
        {"name": "Metropolitan Museum of Art", "category": "Museum", "rating": 4.8, "area": "Upper East Side", "visit_hours": "10:00-17:00", "entry_fee": "$30"},
    ],
    "mumbai": [
        {"name": "Gateway of India", "category": "Landmark", "rating": 4.5, "area": "Colaba", "visit_hours": "24/7", "entry_fee": "Free"},
        {"name": "Elephanta Caves", "category": "Historical", "rating": 4.3, "area": "Elephanta Island", "visit_hours": "9:30-17:30", "entry_fee": "₹40"},
    ],
    "sydney": [
        {"name": "Sydney Opera House", "category": "Landmark", "rating": 4.7, "area": "Bennelong Point", "visit_hours": "9:00-20:30", "entry_fee": "AUD 43"},
        {"name": "Sydney Harbour Bridge", "category": "Landmark", "rating": 4.6, "area": "The Rocks", "visit_hours": "24/7", "entry_fee": "Free (walk)"},
    ],
}

LOCAL_TIPS = {
    "tokyo": {
        "transport": "Get a Suica/Pasmo IC card for trains and buses. The JR Yamanote Line circles central Tokyo.",
        "food": "Try ramen at Fuunji (Shinjuku), sushi at Tsukiji, and melon pan in Asakusa. Convenience store onigiri are excellent.",
        "etiquette": "Bow when greeting. No tipping. Be quiet on trains. Remove shoes indoors.",
        "best_season": "Spring (March-May) for cherry blossoms, Autumn (Oct-Nov) for foliage.",
        "language": "Learn: Sumimasen (excuse me), Arigatou (thank you), Konnichiwa (hello).",
        "budget_per_day": "Budget: $50-80, Mid-range: $100-200, Luxury: $300+",
        "safety": "One of the safest cities in the world. Lost items are often returned.",
        "wifi": "Free WiFi available at stations, convenience stores, and most hotels.",
    },
    "london": {
        "transport": "Get an Oyster card or use contactless. The Tube runs 5:00-00:30.",
        "food": "Try fish & chips, Sunday roast, and a full English breakfast. Borough Market for street food.",
        "etiquette": "Queue properly. Stand on the right on escalators.",
        "best_season": "Summer (June-August) for longest days and outdoor events.",
        "budget_per_day": "Budget: £50-80, Mid-range: £100-200, Luxury: £300+",
    },
    "paris": {
        "transport": "Metro is excellent. Buy a carnet of 10 tickets or get Navigo Découverte.",
        "food": "Croissants from a boulangerie, not a café. Try crêpes in Montparnasse.",
        "etiquette": "Always say Bonjour when entering a shop. Dress neatly.",
        "best_season": "Spring (April-June) or Autumn (September-November).",
        "budget_per_day": "Budget: €50-80, Mid-range: €100-200, Luxury: €300+",
    },
    "new york": {
        "transport": "MetroCard for subway. Walk as much as possible in Manhattan.",
        "food": "Dollar pizza slices, bagels, and food trucks. Halal Guys at 53rd & 6th.",
        "best_season": "Autumn (September-November) for mild weather and foliage.",
        "budget_per_day": "Budget: $80-120, Mid-range: $150-300, Luxury: $500+",
    },
    "mumbai": {
        "transport": "Local trains are fastest. Use Ola/Uber for convenience.",
        "food": "Vada pav, pav bhaji at Juhu Beach, and South Indian at Matunga.",
        "best_season": "Winter (November-February) for pleasant weather.",
        "budget_per_day": "Budget: ₹2000-4000, Mid-range: ₹5000-10000, Luxury: ₹15000+",
    },
    "sydney": {
        "transport": "Opal card for trains, buses, and ferries. The ferry to Manly is scenic.",
        "food": "Try meat pies, flat whites, and fish at Sydney Fish Market.",
        "best_season": "Spring/Summer (October-March) for beaches and outdoor life.",
        "budget_per_day": "Budget: AUD 80-120, Mid-range: AUD 150-300, Luxury: AUD 400+",
    },
}

# ---------------------------------------------------------------------------
# Handlers
# ---------------------------------------------------------------------------

def handle_attractions(input: dict[str, Any]) -> tuple[str, dict[str, Any], str | None]:
    city = input.get("city", "").strip().lower()
    if not city:
        return "error", {}, "Missing required parameter: 'city'"

    data = ATTRACTIONS.get(city)
    if data is None:
        return "error", {}, f"No attraction data for '{city}'. Available: {list(ATTRACTIONS.keys())}"

    category = input.get("category", "").lower()
    results = data
    if category:
        results = [a for a in results if a["category"].lower() == category]

    return "success", {
        "city": city.title(),
        "total_attractions": len(results),
        "attractions": results,
    }, None


def handle_local_tips(input: dict[str, Any]) -> tuple[str, dict[str, Any], str | None]:
    city = input.get("city", "").strip().lower()
    if not city:
        return "error", {}, "Missing required parameter: 'city'"

    tips = LOCAL_TIPS.get(city)
    if tips is None:
        return "error", {}, f"No tips available for '{city}'. Available: {list(LOCAL_TIPS.keys())}"

    return "success", {
        "city": city.title(),
        "tips": tips,
    }, None


HANDLERS = {
    "attractions": handle_attractions,
    "local_tips": handle_local_tips,
}

# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(title="UACP Places Service", version=SERVICE_VERSION)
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
