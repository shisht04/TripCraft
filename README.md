# TripCraft

TripCraft is an AI-powered travel planning agent, built as the Major Project for B.Tech Information Technology at G.L. Bajaj Institute of Technology and Management, Greater Noida, session 2026-27.

It plans a real itinerary: it orders the stops by distance, checks the weather, swaps outdoor stops for indoor ones when rain is likely, works out intercity trains and buses, and adds up the budget honestly. It does not book tickets, and it does not present estimates as live prices.

## Team

- Shisht Tiwari, team leader
- Shaurya Shivhare
- Shrey Gupta
- Supervisor: Mr. Md Sohaib Iqubal

## How to run

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn backend.app:app --reload
```

Then open http://127.0.0.1:8000

On Windows, run `run.bat`. On Mac or Linux, run `./run.sh`. Both create the virtual environment, install the requirements and start the server on port 8000.

## What the app does

- Plan a trip from an origin to one of 8 cities: Jaipur, Varanasi, Delhi, Agra, Udaipur, Jodhpur, Mumbai and Rishikesh, with at least 8 real places per city and at least 3 indoor places per city for rain days.
- Order each day geographically, nearest stop first, starting at 09:00 with a lunch break.
- Show the route on a Leaflet map, with markers and a route line.
- Show weather per day, transport options and a budget breakdown in INR.
- Revise a plan in plain words: slower pace, faster pace, more food, add museum, swap a named place, rain on, rain off.
- Print the itinerary, or copy a plain text summary.

## What works offline vs live

No API key is needed. The planner works fully offline.

- Live, when the network is available: weather from Open-Meteo (no key needed) and road routing from the OSRM demo server. Each plan says which source was used.
- Offline fallback: if either service cannot be reached in a few seconds, the planner uses a haversine road estimate (straight line distance x 1.3, at 28 km/h in the city) and a seasonal weather estimate for the month. The plan still completes, and the source line says so.

## Optional Gemini key

A Gemini key is optional, and only for free form revise notes. Planning never needs it.

```sh
export GEMINI_API_KEY=your-key-here
```

Without it, revise still works, using the built in commands listed above.

## Verified figures and corridors

From the TripCraft final year report, shown in the app as report evaluation figures, not live claims:

- Transit Score 95.2%, Route Score 96.2%, rain adaptation 97.8%, planning latency 2.44 s.

Verified corridors, with fares as nominal estimates:

- Greater Noida to Jaipur, 280 km: Vande Bharat 20978, Delhi Cantt 06:10, 3h 40m, Rs 950 Chair Car; Volvo sleeper bus from Pari Chowk, 5h 15m, Rs 550.
- Greater Noida to Varanasi, 790 km: Vande Bharat 22436, New Delhi 06:00, 8h, Rs 1750 Chair Car; flight from Delhi, about 1h 20m in the air, Rs 3200.

Other routes use distance based nominal estimates, labelled as estimates in the app. No train times or fares are invented for those routes.

## Project structure

```
tripcraft/
  README.md
  requirements.txt
  run.sh
  run.bat
  backend/
    app.py            FastAPI app, API routes, serves the frontend
    planner.py        routing, weather, budgeting, day building, revise
    requirements.txt
    data/
      places.py       real places for 8 cities, verified corridors
  frontend/
    index.html        single page layout
    styles.css        ivory, deep green and terracotta styling
    app.js            form, map, revise, print and copy
```

## API

- `GET /api/health`
- `GET /api/destinations`
- `POST /api/plan` with origin, destination, start_date, days (1-5), travellers, tier (Backpacker, Comfort, Premium), interests, pace, simulate_rain
- `POST /api/revise` with instruction and the current plan
- `GET /api/weather?lat=&lon=&date=`
- `GET /` serves the frontend
