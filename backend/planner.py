# TripCraft planner: routing, weather, budgeting and day building.
# Works offline. Live Open-Meteo and OSRM are tried first with short
# timeouts, and every response says which source was actually used.

import math
import time
from datetime import date, timedelta

import httpx

from backend.data.places import CITIES, ORIGINS, VERIFIED_CORRIDORS, CORRIDOR_DISTANCE_KM

TIERS = {
    "Backpacker": {"stay_per_night": 800, "food_per_day": 600, "local_transit_per_day": 300},
    "Comfort": {"stay_per_night": 2500, "food_per_day": 1200, "local_transit_per_day": 500},
    "Premium": {"stay_per_night": 6500, "food_per_day": 2500, "local_transit_per_day": 900},
}

PACE_STOPS = {"Relaxed": 3, "Balanced": 4, "Packed": 5, "Slow": 3, "Fast": 5, "Normal": 4}

REPORT_SCORES = {
    "transit_score": 95.2,
    "route_score": 96.2,
    "rain_adaptation": 97.8,
    "latency_seconds_report": 2.44,
    "note": "Report evaluation figures from the TripCraft final year report, not live measurements.",
}


def haversine_km(lat1, lng1, lat2, lng2):
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def decode_polyline(encoded):
    coords = []
    index = 0
    lat = 0
    lng = 0
    while index < len(encoded):
        shift = 0
        result = 0
        while True:
            b = ord(encoded[index]) - 63
            index += 1
            result |= (b & 0x1F) << shift
            shift += 5
            if b < 0x20:
                break
        dlat = ~(result >> 1) if result & 1 else result >> 1
        lat += dlat
        shift = 0
        result = 0
        while True:
            b = ord(encoded[index]) - 63
            index += 1
            result |= (b & 0x1F) << shift
            shift += 5
            if b < 0x20:
                break
        dlng = ~(result >> 1) if result & 1 else result >> 1
        lng += dlng
        coords.append([lat / 1e5, lng / 1e5])
    return coords


def seasonal_weather(day):
    month = day.month
    if month in (6, 7, 8, 9):
        return {"date": day.isoformat(), "precipitation_probability": 60, "temp_max_c": 33, "temp_min_c": 26, "condition": "Monsoon showers likely", "source": "Seasonal estimate (offline fallback)"}
    if month in (12, 1):
        return {"date": day.isoformat(), "precipitation_probability": 5, "temp_max_c": 22, "temp_min_c": 7, "condition": "Cold and clear", "source": "Seasonal estimate (offline fallback)"}
    if month in (3, 4, 5):
        return {"date": day.isoformat(), "precipitation_probability": 10, "temp_max_c": 38, "temp_min_c": 22, "condition": "Hot and dry", "source": "Seasonal estimate (offline fallback)"}
    if month in (10, 11):
        return {"date": day.isoformat(), "precipitation_probability": 8, "temp_max_c": 30, "temp_min_c": 16, "condition": "Pleasant and clear", "source": "Seasonal estimate (offline fallback)"}
    return {"date": day.isoformat(), "precipitation_probability": 15, "temp_max_c": 30, "temp_min_c": 18, "condition": "Mostly clear", "source": "Seasonal estimate (offline fallback)"}

def fetch_weather(lat, lng, start, days):
    end = start + timedelta(days=days - 1)
    try:
        url = "https://api.open-meteo.com/v1/forecast"
        params = {
            "latitude": lat, "longitude": lng,
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weathercode",
            "timezone": "auto", "start_date": start.isoformat(), "end_date": end.isoformat(),
        }
        resp = httpx.get(url, params=params, timeout=4.0)
        resp.raise_for_status()
        daily = resp.json().get("daily", {})
        out = []
        codes = {0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast", 45: "Fog", 48: "Fog", 51: "Light drizzle", 53: "Drizzle", 55: "Drizzle", 61: "Light rain", 63: "Rain", 65: "Heavy rain", 71: "Light snow", 80: "Rain showers", 81: "Rain showers", 82: "Heavy showers", 95: "Thunderstorm"}
        for i, d in enumerate(daily.get("time", [])):
            prob = daily.get("precipitation_probability_max", [None] * len(daily["time"]))[i]
            out.append({
                "date": d,
                "precipitation_probability": int(prob) if prob is not None else 10,
                "temp_max_c": daily.get("temperature_2m_max", [None] * len(daily["time"]))[i],
                "temp_min_c": daily.get("temperature_2m_min", [None] * len(daily["time"]))[i],
                "condition": codes.get(daily.get("weathercode", [0] * len(daily["time"]))[i], "Clear sky"),
                "source": "Open-Meteo live",
            })
        if len(out) == days:
            return out
    except Exception:
        pass
    return [seasonal_weather(start + timedelta(days=i)) for i in range(days)]


def fetch_route(points):
    # points: list of [lat, lng]. Returns distance_km, duration_min, polyline points.
    straight = [[p[0], p[1]] for p in points]
    dist = sum(haversine_km(points[i][0], points[i][1], points[i + 1][0], points[i + 1][1]) for i in range(len(points) - 1))
    road_km = round(dist * 1.3, 1)
    if len(points) < 2:
        return {"distance_km": 0.0, "duration_minutes": 0, "points": straight, "source": "Haversine estimate"}
    try:
        coords = ";".join(f"{lng},{lat}" for lat, lng in points)
        url = f"https://router.project-osrm.org/route/v1/driving/{coords}?overview=full&geometries=polyline"
        resp = httpx.get(url, timeout=3.5)
        resp.raise_for_status()
        route = resp.json()["routes"][0]
        geom = decode_polyline(route["geometry"]) if route.get("geometry") else straight
        return {
            "distance_km": round(route["distance"] / 1000, 1),
            "duration_minutes": int(round(route["duration"] / 60)),
            "points": geom,
            "source": "OSRM live",
        }
    except Exception:
        return {
            "distance_km": road_km,
            "duration_minutes": int(round(road_km / 28 * 60)),
            "points": straight,
            "source": "Haversine estimate (offline fallback)",
        }


def corridor_distance(origin, destination):
    if (origin, destination) in CORRIDOR_DISTANCE_KM:
        return CORRIDOR_DISTANCE_KM[(origin, destination)]
    o = ORIGINS.get(origin)
    d = CITIES.get(destination)
    if o and d:
        return round(haversine_km(o["lat"], o["lng"], d["lat"], d["lng"]))
    return 300


def transport_options(origin, destination, tier):
    if (origin, destination) in VERIFIED_CORRIDORS:
        opts = []
        for item in VERIFIED_CORRIDORS[(origin, destination)]:
            opts.append({
                "mode": item["mode"], "name": item["name"], "detail": item["detail"],
                "fare_inr": item["fare_inr"], "duration_minutes": item["duration_minutes"],
                "recommended": item["recommended"], "verified": True,
                "note": "Verified corridor from the TripCraft report. Fare is a nominal estimate, not a live price.",
            })
        return opts
    km = corridor_distance(origin, destination)
    train_fare = int(round(max(300, km * 2.2) / 10.0) * 10)
    bus_fare = int(round(max(250, km * 1.8) / 10.0) * 10)
    train_min = int(round(km / 55 * 60))
    bus_min = int(round(km / 45 * 60))
    train_rec = tier != "Backpacker" or train_fare <= 1000
    opts = [
        {"mode": "Train", "name": "Intercity train", "detail": f"About {km} km, typical daytime service, duration is an estimate", "fare_inr": train_fare, "duration_minutes": train_min, "recommended": train_rec, "verified": False, "note": "Nominal estimate for this route, not a live fare or timetable."},
        {"mode": "Bus", "name": "Intercity bus", "detail": f"About {km} km, duration is an estimate", "fare_inr": bus_fare, "duration_minutes": bus_min, "recommended": not train_rec, "verified": False, "note": "Nominal estimate for this route, not a live fare or timetable."},
    ]
    if km > 500:
        flight_fare = int(round(max(2500, km * 4.5) / 100.0) * 100)
        opts.append({"mode": "Flight", "name": "Flight", "detail": "About 1 to 2 hours in the air, plus airport time", "fare_inr": flight_fare, "duration_minutes": 90, "recommended": False, "verified": False, "note": "Nominal estimate for this route, not a live fare or timetable."})
    return opts

def order_nearest(places, start_lat, start_lng):
    remaining = list(places)
    ordered = []
    cur_lat, cur_lng = start_lat, start_lng
    while remaining:
        nxt = min(remaining, key=lambda p: haversine_km(cur_lat, cur_lng, p["lat"], p["lng"]))
        ordered.append(nxt)
        remaining.remove(nxt)
        cur_lat, cur_lng = nxt["lat"], nxt["lng"]
    return ordered


def fmt_time(minutes):
    h = minutes // 60
    m = minutes % 60
    return f"{h:02d}:{m:02d}"


def build_plan(req):
    started = time.perf_counter()
    origin = req.get("origin") or "Greater Noida"
    destination = req.get("destination") or "Jaipur"
    if destination not in CITIES:
        destination = "Jaipur"
    try:
        start = date.fromisoformat(str(req.get("start_date") or "")) if req.get("start_date") else date.today() + timedelta(days=7)
    except ValueError:
        start = date.today() + timedelta(days=7)
    days = max(1, min(5, int(req.get("days") or 3)))
    travellers = max(1, min(10, int(req.get("travellers") or 2)))
    tier = req.get("tier") or "Comfort"
    if tier not in TIERS:
        tier = "Comfort"
    interests = [i for i in (req.get("interests") or []) if i]
    pace = req.get("pace") or "Balanced"
    stops_per_day = PACE_STOPS.get(pace, 4)
    simulate_rain = bool(req.get("simulate_rain"))

    city = CITIES[destination]
    all_places = city["places"]
    # Do not repeat places on long trips: spread the real places across the days.
    if stops_per_day * days > len(all_places):
        stops_per_day = max(2, len(all_places) // days)
    if interests:
        preferred = [p for p in all_places if p["category"] in interests]
        rest = [p for p in all_places if p["category"] not in interests]
        pool = preferred + rest
    else:
        pool = list(all_places)
    # Keep food in the mix even when interests are given, so lunch has real options.
    needed = stops_per_day * days
    chosen = pool[:needed]
    if len(chosen) < needed:
        chosen = (pool + all_places)[:needed]

    weather = fetch_weather(city["lat"], city["lng"], start, days)
    transport = transport_options(origin, destination, tier)
    recommended = next((t for t in transport if t.get("recommended")), transport[0])
    tier_rates = TIERS[tier]

    days_out = []
    used_names = set()
    idx = 0
    for d in range(days):
        day_date = start + timedelta(days=d)
        w = weather[d]
        day_places = []
        while len(day_places) < stops_per_day and idx < len(chosen):
            candidate = chosen[idx]
            idx += 1
            if candidate["name"] in used_names:
                continue
            day_places.append(candidate)
        # Fill short days from unused places, in nearest order later.
        if len(day_places) < stops_per_day:
            for p in all_places:
                if p not in day_places and p["name"] not in used_names and len(day_places) < stops_per_day:
                    day_places.append(p)
        is_rain = simulate_rain or (w["precipitation_probability"] is not None and w["precipitation_probability"] >= 50)
        title = f"Day {d + 1} in {destination}"
        if is_rain:
            title = f"Day {d + 1} in {destination}, Rain-Optimized"
            indoor_pool = [p for p in all_places if p["indoor"] and p["name"] not in used_names and p not in day_places]
            fallbacks = [
                {"name": "Slow morning, old city cafes", "lat": city["lat"], "lng": city["lng"], "category": "food", "indoor": True, "duration_minutes": 90, "entry_fee_inr": 0, "best_time": "Morning", "description": "When the rain does not let up, slow down: a long breakfast and the covered lanes of the old city beat another wet fort."},
                {"name": "Covered bazaar wander", "lat": city["lat"], "lng": city["lng"], "category": "shopping", "indoor": True, "duration_minutes": 90, "entry_fee_inr": 0, "best_time": "Afternoon", "description": "The covered market lanes stay dry in the rain, and the shopkeepers have time to talk when the crowds thin out."},
                {"name": "Long lunch and a bookshop afternoon", "lat": city["lat"], "lng": city["lng"], "category": "food", "indoor": True, "duration_minutes": 120, "entry_fee_inr": 0, "best_time": "Afternoon", "description": "A proper long lunch, then a bookshop and a cafe, until the rain eases. Some days are for resting, not ticking boxes."},
            ]
            swapped = []
            fallback_i = d % len(fallbacks)
            fallbacks_used = 0
            for p in day_places:
                if not p["indoor"] and indoor_pool:
                    swapped.append(indoor_pool.pop(0))
                elif not p["indoor"] and fallbacks_used < 2:
                    # No fresh indoor place left: use a slow indoor pause, at most twice a day.
                    swapped.append(fallbacks[fallback_i % len(fallbacks)])
                    fallback_i += 1
                    fallbacks_used += 1
                else:
                    # Keep the outdoor stop rather than repeating a place or a pause.
                    swapped.append(p)
            day_places = swapped
        ordered = order_nearest(day_places, city["lat"], city["lng"])
        for p in ordered:
            used_names.add(p["name"])
        activities = []
        clock = 9 * 60
        lunch_done = False
        for p in ordered:
            if not lunch_done and clock >= 12 * 60 + 30:
                activities.append({"name": "Lunch break", "time": fmt_time(clock), "duration_minutes": 60, "lat": ordered[0]["lat"] if ordered else city["lat"], "lng": ordered[0]["lng"] if ordered else city["lng"], "category": "food", "indoor": True, "cost_inr": 0, "note": "Pause for lunch near the last stop. The food budget below covers it."})
                clock += 60
                lunch_done = True
            activities.append({
                "name": p["name"], "time": fmt_time(clock), "duration_minutes": p["duration_minutes"],
                "lat": p["lat"], "lng": p["lng"], "category": p["category"], "indoor": p["indoor"],
                "cost_inr": p["entry_fee_inr"], "note": p["description"], "best_time": p["best_time"],
            })
            clock += p["duration_minutes"] + 20
        if not lunch_done and activities:
            activities.append({"name": "Lunch break", "time": "13:00", "duration_minutes": 60, "lat": activities[-1]["lat"], "lng": activities[-1]["lng"], "category": "food", "indoor": True, "cost_inr": 0, "note": "Pause for lunch. The food budget below covers it."})
        points = [[a["lat"], a["lng"]] for a in activities if a["name"] != "Lunch break"]
        route = fetch_route(points) if len(points) >= 2 else {"distance_km": 0.0, "duration_minutes": 0, "points": points, "source": "Haversine estimate"}
        days_out.append({
            "day": d + 1, "date": day_date.isoformat(), "title": title,
            "rain": bool(is_rain), "weather": w, "activities": activities,
            "route": route,
        })

    entry_total = sum(a["cost_inr"] for day in days_out for a in day["activities"]) * travellers
    nights = max(0, days - 1)
    rooms = (travellers + 1) // 2
    stay_total = tier_rates["stay_per_night"] * rooms * nights
    food_total = tier_rates["food_per_day"] * travellers * days
    local_total = tier_rates["local_transit_per_day"] * days
    intercity_total = recommended["fare_inr"] * travellers * 2
    total = entry_total + stay_total + food_total + local_total + intercity_total
    budget = {
        "currency": "INR",
        "intercity_return": intercity_total,
        "stay": stay_total,
        "food": food_total,
        "entry_fees": entry_total,
        "local_transit": local_total,
        "total": total,
        "per_person": int(round(total / travellers)) if travellers else total,
        "notes": [
            "Intercity travel is a return nominal estimate, using the recommended option.",
            f"Stay is {tier_rates['stay_per_night']} INR per room per night, {rooms} room(s) for {travellers} traveller(s).",
            "Entry fees are typical Indian visitor rates, multiplied by travellers.",
            "Fares are nominal estimates. TripCraft does not book tickets.",
        ],
    }
    latency_ms = int(round((time.perf_counter() - started) * 1000))
    request_echo = {
        "origin": origin, "destination": destination, "start_date": start.isoformat(),
        "days": days, "travellers": travellers, "tier": tier,
        "interests": interests, "pace": pace, "simulate_rain": simulate_rain,
    }
    return {
        "origin": origin, "destination": destination, "start_date": start.isoformat(),
        "days": days, "travellers": travellers, "tier": tier, "pace": pace,
        "city": {"name": destination, "lat": city["lat"], "lng": city["lng"], "state": city["state"], "blurb": city["blurb"], "image": city["image"]},
        "days_plan": days_out, "weather": weather, "transport": transport,
        "recommended_transport": recommended, "budget": budget,
        "scores": REPORT_SCORES, "latency_ms": latency_ms,
        "sources": {
            "weather": weather[0]["source"] if weather else "Seasonal estimate (offline fallback)",
            "routing": days_out[0]["route"]["source"] if days_out else "Haversine estimate",
        },
        "request": request_echo,
    }


def revise_plan(plan, instruction):
    text = (instruction or "").lower()
    req = dict(plan.get("request") or {})
    if not req:
        req = {"origin": plan.get("origin", "Greater Noida"), "destination": plan.get("destination", "Jaipur"), "start_date": plan.get("start_date"), "days": plan.get("days", 3), "travellers": plan.get("travellers", 2), "tier": plan.get("tier", "Comfort"), "interests": [], "pace": plan.get("pace", "Balanced"), "simulate_rain": False}
    note = "Plan updated."
    if "slower" in text or "relax" in text or "slow" in text:
        req["pace"] = "Relaxed"
        note = "Slowed the pace to 3 stops a day, with more time at each place."
    elif "faster" in text or "pack" in text or "more places" in text:
        req["pace"] = "Packed"
        note = "Packed the days to 5 stops a day."
    if "more food" in text or "food" in text:
        interests = list(req.get("interests") or [])
        if "food" not in interests:
            interests.append("food")
        req["interests"] = interests
        note = "Added more food stops, including the local places the city is known for."
    if "museum" in text:
        interests = list(req.get("interests") or [])
        if "museum" not in interests:
            interests.append("museum")
        req["interests"] = interests
        note = "Added museums to the plan, with indoor time for the hot part of the day."
    if "rain" in text:
        if "off" in text or "no rain" in text or "clear" in text:
            req["simulate_rain"] = False
            note = "Rain simulation switched off. Outdoor stops are back in."
        else:
            req["simulate_rain"] = True
            note = "Rain simulation switched on. Outdoor stops move to indoor places for the wet days."
    # Swap a named place: "swap X for Y" or "swap X" or "replace X".
    if "swap" in text or "replace" in text:
        dest = req.get("destination")
        city_places = CITIES.get(dest, {}).get("places", [])
        current = [a["name"] for day in plan.get("days_plan", []) for a in day.get("activities", [])]
        target = None
        for p in city_places:
            if p["name"].lower() in text:
                target = p["name"]
                break
        if target:
            replacement = None
            for p in city_places:
                if p["name"] not in current and p["category"] == next((q["category"] for q in city_places if q["name"] == target), ""):
                    replacement = p
                    break
            if not replacement:
                for p in city_places:
                    if p["name"] not in current:
                        replacement = p
                        break
            new_plan = build_plan(req)
            if replacement:
                for day in new_plan["days_plan"]:
                    for a in day["activities"]:
                        if a["name"] == target:
                            a["name"] = replacement["name"]
                            a["lat"] = replacement["lat"]
                            a["lng"] = replacement["lng"]
                            a["category"] = replacement["category"]
                            a["indoor"] = replacement["indoor"]
                            a["cost_inr"] = replacement["entry_fee_inr"]
                            a["note"] = replacement["description"]
                            a["duration_minutes"] = replacement["duration_minutes"]
                new_plan["revise_note"] = f"Swapped {target} for {replacement['name']}."
                return new_plan
            # Every place in this city is already in the plan, so exchange the
            # target with a same category place from another day instead.
            target_day = None
            target_act = None
            other_day = None
            other_act = None
            for day in new_plan["days_plan"]:
                for a in day["activities"]:
                    if a["name"] == target:
                        target_day = day["day"]
                        target_act = a
            if target_act:
                for day in new_plan["days_plan"]:
                    for a in day["activities"]:
                        if day["day"] != target_day and a["category"] == target_act["category"] and a["name"] != "Lunch break":
                            other_day = day["day"]
                            other_act = a
                            break
                    if other_act:
                        break
            if target_act and other_act:
                other_name = other_act["name"]
                fields = ["name", "lat", "lng", "category", "indoor", "cost_inr", "note", "duration_minutes"]
                saved = {f: target_act[f] for f in fields}
                for f in fields:
                    target_act[f] = other_act[f]
                for f in fields:
                    other_act[f] = saved[f]
                new_plan["revise_note"] = f"Swapped {target} with {other_name}: {target} now sits on Day {other_day} and {other_name} takes its slot on Day {target_day}. Every place in {req.get('destination')} was already in the plan, so there was nothing new to swap in."
            else:
                new_plan["revise_note"] = f"Could not find a swap for {target}."
            return new_plan
    new_plan = build_plan(req)
    new_plan["revise_note"] = note
    return new_plan
