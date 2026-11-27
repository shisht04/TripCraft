# TripCraft backend: FastAPI, no database, no API key required.
# Optional GEMINI_API_KEY is used only for free form revise notes, never for planning.

import os
from datetime import date, timedelta
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.data.places import CITIES, ORIGINS
from backend.planner import build_plan, fetch_weather, revise_plan, seasonal_weather

app = FastAPI(title="TripCraft", version="1.0.0")

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"


class PlanRequest(BaseModel):
    origin: str = "Greater Noida"
    destination: str = "Jaipur"
    start_date: str | None = None
    days: int = Field(default=3, ge=1, le=5)
    travellers: int = Field(default=2, ge=1, le=10)
    tier: str = "Comfort"
    interests: list[str] = []
    pace: str = "Balanced"
    simulate_rain: bool = False


class ReviseRequest(BaseModel):
    instruction: str
    plan: dict | None = None
    request: dict | None = None


@app.get("/api/health")
def health():
    total_places = sum(len(c["places"]) for c in CITIES.values())
    return {
        "status": "ok",
        "service": "TripCraft",
        "version": "1.0.0",
        "cities": sorted(CITIES.keys()),
        "places": total_places,
        "gemini_enabled": bool(os.environ.get("GEMINI_API_KEY")),
        "sources": ["Open-Meteo weather", "OSRM routing", "Haversine and seasonal fallback"],
    }


@app.get("/api/destinations")
def destinations():
    out = []
    for name, c in CITIES.items():
        out.append({
            "name": name, "state": c["state"], "lat": c["lat"], "lng": c["lng"],
            "blurb": c["blurb"], "image": c["image"], "places": len(c["places"]),
            "indoor_places": sum(1 for p in c["places"] if p["indoor"]),
        })
    return {"destinations": out, "origins": sorted(ORIGINS.keys())}


@app.post("/api/plan")
def plan(req: PlanRequest):
    return build_plan(req.model_dump())


@app.post("/api/revise")
def revise(req: ReviseRequest):
    if not req.instruction.strip():
        raise HTTPException(status_code=400, detail="Instruction is empty.")
    plan = req.plan
    if plan is None and req.request:
        plan = build_plan(req.request)
    if plan is None:
        raise HTTPException(status_code=400, detail="Send the current plan with the revise request.")
    result = revise_plan(plan, req.instruction)
    # Optional Gemini note for free form instructions that matched no keyword.
    key = os.environ.get("GEMINI_API_KEY")
    text = req.instruction.lower()
    known = any(k in text for k in ["slower", "faster", "food", "museum", "rain", "swap", "replace", "relax", "pack"])
    if key and not known:
        try:
            resp = httpx.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={key}",
                json={"contents": [{"parts": [{"text": f"In one short sentence, acknowledge this trip change for a {result['destination']} itinerary: {req.instruction}"}]}]},
                timeout=5.0,
            )
            parts = resp.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
            if parts:
                result["revise_note"] = parts[0].get("text", result.get("revise_note", ""))
        except Exception:
            pass
    return result


@app.get("/api/weather")
def weather(lat: float, lon: float, date_str: str | None = Query(default=None, alias="date")):
    try:
        target = date.fromisoformat(date_str) if date_str else date.today()
    except ValueError:
        target = date.today()
    result = fetch_weather(lat, lon, target, 1)
    if result:
        return result[0]
    return seasonal_weather(target)


@app.get("/")
def index():
    return FileResponse(FRONTEND_DIR / "index.html")


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")
