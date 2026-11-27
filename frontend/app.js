// TripCraft frontend: form, plan rendering, Leaflet map, revise, print and copy.
let currentPlan = null;
let map = null;
let mapLayers = null;
let allDestinations = [];
let carouselIndex = 0;
let carouselTimer = null;

const inr = (n) => "Rs " + Number(n || 0).toLocaleString("en-IN");
const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));

async function loadDestinations() {
  const res = await fetch("/api/destinations");
  const data = await res.json();
  allDestinations = data.destinations || [];
  const originSel = document.getElementById("origin");
  const destSel = document.getElementById("destination");
  data.origins.forEach((o) => {
    const opt = document.createElement("option");
    opt.value = o; opt.textContent = o;
    if (o === "Greater Noida") opt.selected = true;
    originSel.appendChild(opt);
  });
  data.destinations.forEach((d) => {
    const opt = document.createElement("option");
    opt.value = d.name; opt.textContent = d.name + ", " + d.state;
    if (d.name === "Jaipur") opt.selected = true;
    destSel.appendChild(opt);
  });
  const d = new Date();
  d.setDate(d.getDate() + 7);
  document.getElementById("start-date").value = d.toISOString().slice(0, 10);
  renderGallery();
  renderCarousel();
}

function planDestination(name) {
  document.getElementById("destination").value = name;
  submitPlan(readForm());
}

function renderGallery() {
  const grid = document.getElementById("dest-grid");
  if (!grid || !allDestinations.length) return;
  grid.innerHTML = "";
  allDestinations.forEach((d) => {
    const card = document.createElement("article");
    card.className = "dest-card";
    card.tabIndex = 0;
    card.setAttribute("role", "button");
    card.setAttribute("aria-label", "Plan a trip to " + d.name);
    card.innerHTML = "<img src='" + esc(d.image) + "' alt='" + esc(d.name) + "' loading='lazy' onerror=\"this.style.display='none'\">" +
      "<div class='dest-body'><h3>" + esc(d.name) + "</h3>" +
      "<p class='dest-state'>" + esc(d.state) + "</p>" +
      "<p>" + esc(d.blurb) + "</p>" +
      "<div class='dest-foot'><span>" + esc(d.places) + " places to see</span><span>Plan this trip &rarr;</span></div></div>";
    card.addEventListener("click", () => planDestination(d.name));
    card.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); planDestination(d.name); }
    });
    grid.appendChild(card);
  });
}

function showSlide(i) {
  if (!allDestinations.length) return;
  carouselIndex = (i + allDestinations.length) % allDestinations.length;
  const d = allDestinations[carouselIndex];
  document.querySelectorAll("#carousel-slides img").forEach((img, idx) => {
    img.classList.toggle("active", idx === carouselIndex);
  });
  document.getElementById("carousel-title").textContent = d.name;
  document.getElementById("carousel-blurb").textContent = d.blurb;
  document.querySelectorAll("#carousel-dots button").forEach((dot, idx) => {
    dot.classList.toggle("active", idx === carouselIndex);
  });
}

function renderCarousel() {
  const slides = document.getElementById("carousel-slides");
  const dots = document.getElementById("carousel-dots");
  if (!slides || !allDestinations.length) return;
  slides.innerHTML = "";
  dots.innerHTML = "";
  allDestinations.forEach((d, idx) => {
    const img = document.createElement("img");
    img.src = d.image; img.alt = d.name;
    if (idx === 0) img.classList.add("active");
    img.onerror = () => { img.style.display = "none"; };
    slides.appendChild(img);
    const dot = document.createElement("button");
    dot.type = "button";
    dot.setAttribute("aria-label", "Show " + d.name);
    if (idx === 0) dot.classList.add("active");
    dot.addEventListener("click", () => { showSlide(idx); restartCarousel(); });
    dots.appendChild(dot);
  });
  showSlide(0);
  restartCarousel();
}

function restartCarousel() {
  if (carouselTimer) clearInterval(carouselTimer);
  carouselTimer = setInterval(() => showSlide(carouselIndex + 1), 5000);
}

function readForm() {
  const interests = Array.from(document.querySelectorAll("#interests input:checked")).map((el) => el.value);
  return {
    origin: document.getElementById("origin").value,
    destination: document.getElementById("destination").value,
    start_date: document.getElementById("start-date").value,
    days: parseInt(document.getElementById("days").value, 10),
    travellers: parseInt(document.getElementById("travellers").value, 10),
    tier: document.getElementById("tier").value,
    interests,
    pace: document.getElementById("pace").value,
    simulate_rain: document.getElementById("simulate-rain").checked,
  };
}

async function submitPlan(payload) {
  const status = document.getElementById("status");
  status.textContent = "Planning your trip, checking weather and roads...";
  try {
    const res = await fetch("/api/plan", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error("Plan request failed");
    const plan = await res.json();
    currentPlan = plan;
    renderPlan(plan);
    status.textContent = "Done in " + plan.latency_ms + " ms. Weather: " + plan.sources.weather + ". Routing: " + plan.sources.routing + ".";
  } catch (e) {
    status.textContent = "Could not reach the planner. Check the server is running on http://127.0.0.1:8000 and try again.";
  }
}

function renderPlan(plan) {
  document.getElementById("empty-state").hidden = true;
  document.getElementById("plan-output").hidden = false;
  const city = plan.city;
  document.getElementById("hero-kicker").textContent = plan.origin + " to " + city.name + ", " + city.state;
  document.getElementById("hero-title").textContent = plan.days + " days in " + city.name;
  document.getElementById("hero-blurb").textContent = city.blurb;
  const img = document.getElementById("hero-img");
  const fallback = document.getElementById("hero-fallback");
  img.hidden = true; fallback.hidden = true;
  img.onerror = () => { img.hidden = true; fallback.hidden = false; };
  img.onload = () => { img.hidden = false; fallback.hidden = true; };
  img.src = city.image; img.alt = city.name;
  fallback.textContent = "";

  document.getElementById("meta-strip").innerHTML = [
    "<span class='meta-chip'><strong>" + esc(plan.travellers) + "</strong> travellers</span>",
    "<span class='meta-chip'><strong>" + esc(plan.tier) + "</strong> tier</span>",
    "<span class='meta-chip'><strong>" + esc(plan.pace) + "</strong> pace</span>",
    "<span class='meta-chip'>Planned in <strong>" + esc(plan.latency_ms) + " ms</strong></span>",
    "<span class='meta-chip'>Transit Score <strong>" + plan.scores.transit_score + "%</strong> (report)</span>",
    "<span class='meta-chip'>Route Score <strong>" + plan.scores.route_score + "%</strong> (report)</span>",
  ].join("");

  document.getElementById("weather-strip").innerHTML = plan.weather.map((w) => {
    const rain = w.precipitation_probability >= 50;
    return "<div class='weather-card" + (rain ? " rain" : "") + "'><strong>" + esc(w.date) + "</strong>" +
      esc(w.condition) + "<br>" + esc(w.temp_min_c) + " to " + esc(w.temp_max_c) + " C<br>Rain chance " + esc(w.precipitation_probability) + "%" +
      "<br><span class='small'>" + esc(w.source) + "</span></div>";
  }).join("");

  document.getElementById("transport-grid").innerHTML = plan.transport.map((t) => {
    return "<div class='transport-card" + (t.recommended ? " recommended" : "") + "'>" +
      (t.recommended ? "<span class='badge'>Recommended</span>" : "") +
      "<h4>" + esc(t.mode) + ": " + esc(t.name) + "</h4>" +
      "<p>" + esc(t.detail) + "</p>" +
      "<p class='fare'>" + inr(t.fare_inr) + " <span class='small'>per person, one way</span></p>" +
      "<p class='small'>About " + Math.floor(t.duration_minutes / 60) + "h " + (t.duration_minutes % 60) + "m. " + esc(t.note) + "</p></div>";
  }).join("");

  const b = plan.budget;
  const rows = [
    ["Intercity travel (return)", b.intercity_return],
    ["Stay (" + Math.max(0, plan.days - 1) + " nights)", b.stay],
    ["Food", b.food],
    ["Entry fees", b.entry_fees],
    ["Local transit", b.local_transit],
  ];
  const max = Math.max.apply(null, rows.map((r) => r[1]).concat([1]));
  document.getElementById("budget").innerHTML = rows.map((r) => {
    const pct = Math.round((r[1] / max) * 100);
    return "<div class='budget-row'><span>" + esc(r[0]) + "</span><span class='budget-bar'><span style='width:" + pct + "%'></span></span><strong>" + inr(r[1]) + "</strong></div>";
  }).join("") + "<p class='budget-total'>Total " + inr(b.total) + " &middot; " + inr(b.per_person) + " per person</p>" +
    "<p class='small'>" + b.notes.map(esc).join("<br>") + "</p>";

  document.getElementById("route-source").textContent = "Routing: " + plan.sources.routing + ". Weather: " + plan.sources.weather + ".";
  renderDays(plan);
  renderMap(plan);
  document.getElementById("plan-output").scrollIntoView({behavior: "smooth", block: "start"});
}

function renderDays(plan) {
  document.getElementById("days").innerHTML = plan.days_plan.map((day) => {
    const acts = day.activities.map((a) => {
      return "<div class='activity'><span class='time'>" + esc(a.time) + "</span><div>" +
        "<h5>" + esc(a.name) + "</h5>" +
        "<p><span class='tag'>" + esc(a.category) + "</span>" + (a.indoor ? "<span class='tag'>Indoor</span>" : "") + esc(a.note || "") + "</p>" +
        "</div><span class='cost'>" + a.duration_minutes + " min" + (a.cost_inr ? "<br>" + inr(a.cost_inr) : "") + "</span></div>";
    }).join("");
    return "<div class='day-card" + (day.rain ? " rain-day" : "") + "'><h4>" + esc(day.title) + "</h4>" +
      "<p class='day-meta'>" + esc(day.date) + " &middot; " + esc(day.weather.condition) + ", " + esc(day.weather.temp_min_c) + " to " + esc(day.weather.temp_max_c) + " C, rain chance " + esc(day.weather.precipitation_probability) + "% &middot; Route " + esc(day.route.distance_km) + " km, about " + esc(day.route.duration_minutes) + " min by road</p>" +
      acts + "</div>";
  }).join("");
}

function renderMap(plan) {
  const el = document.getElementById("map");
  if (!window.L) { el.textContent = "Map library did not load. The day plans above still work."; return; }
  if (!map) {
    map = L.map("map");
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {maxZoom: 18, attribution: "Map data OpenStreetMap contributors"}).addTo(map);
  }
  if (mapLayers) map.removeLayer(mapLayers);
  mapLayers = L.layerGroup();
  const bounds = [];
  plan.days_plan.forEach((day, di) => {
    const pts = day.route.points || [];
    if (pts.length > 1) {
      mapLayers.addLayer(L.polyline(pts, {color: di === 0 ? "#c25e3a" : "#1d3a2f", weight: 4}));
    }
    day.activities.forEach((a) => {
      if (a.name === "Lunch break") return;
      bounds.push([a.lat, a.lng]);
      mapLayers.addLayer(L.marker([a.lat, a.lng]).bindPopup("<strong>" + esc(a.name) + "</strong><br>Day " + day.day + ", " + esc(a.time)));
    });
  });
  mapLayers.addTo(map);
  if (bounds.length) map.fitBounds(bounds, {padding: [30, 30]});
  else map.setView([plan.city.lat, plan.city.lng], 12);
  setTimeout(() => { if (map) map.invalidateSize(); }, 100);
}

async function revisePlan() {
  const input = document.getElementById("revise-input");
  const status = document.getElementById("revise-status");
  const instruction = input.value.trim();
  if (!instruction) { status.textContent = "Type a change first, for example: slower pace."; return; }
  if (!currentPlan) { status.textContent = "Plan a trip first."; return; }
  status.textContent = "Revising...";
  try {
    const res = await fetch("/api/revise", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({instruction, plan: currentPlan}),
    });
    if (!res.ok) throw new Error("Revise failed");
    const plan = await res.json();
    currentPlan = plan;
    renderPlan(plan);
    document.getElementById("revise-status").textContent = plan.revise_note || "Plan updated.";
  } catch (e) {
    status.textContent = "Revise did not work. Try again.";
  }
}

function summaryText(plan) {
  const lines = [];
  lines.push("TripCraft: " + plan.origin + " to " + plan.destination + ", " + plan.days + " days from " + plan.start_date + ", " + plan.travellers + " travellers, " + plan.tier + " tier.");
  lines.push("Budget total " + inr(plan.budget.total) + " (" + inr(plan.budget.per_person) + " per person). Fares are nominal estimates, TripCraft does not book tickets.");
  lines.push("Getting there: " + plan.transport.map((t) => t.mode + " " + t.name + " " + inr(t.fare_inr) + " per person" + (t.recommended ? " (recommended)" : "")).join("; ") + ".");
  plan.days_plan.forEach((day) => {
    lines.push(day.title + " (" + day.date + "): " + day.activities.map((a) => a.time + " " + a.name).join("; ") + ".");
  });
  return lines.join("\n");
}

document.addEventListener("DOMContentLoaded", () => {
  loadDestinations();
  document.getElementById("carousel-prev").addEventListener("click", () => { showSlide(carouselIndex - 1); restartCarousel(); });
  document.getElementById("carousel-next").addEventListener("click", () => { showSlide(carouselIndex + 1); restartCarousel(); });
  document.getElementById("carousel-plan").addEventListener("click", () => {
    if (allDestinations.length) planDestination(allDestinations[carouselIndex].name);
  });
  document.getElementById("carousel").addEventListener("mouseenter", () => { if (carouselTimer) clearInterval(carouselTimer); });
  document.getElementById("carousel").addEventListener("mouseleave", restartCarousel);
  document.getElementById("btn-surprise").addEventListener("click", () => {
    if (!allDestinations.length) return;
    const pick = allDestinations[Math.floor(Math.random() * allDestinations.length)];
    planDestination(pick.name);
  });
  document.getElementById("plan-form").addEventListener("submit", (e) => {
    e.preventDefault();
    submitPlan(readForm());
  });
  document.getElementById("revise-btn").addEventListener("click", revisePlan);
  document.getElementById("revise-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); revisePlan(); }
  });
  document.getElementById("btn-jaipur").addEventListener("click", () => {
    document.getElementById("origin").value = "Greater Noida";
    document.getElementById("destination").value = "Jaipur";
    document.getElementById("days").value = 3;
    document.getElementById("tier").value = "Comfort";
    submitPlan(readForm());
  });
  document.getElementById("btn-varanasi").addEventListener("click", () => {
    document.getElementById("origin").value = "Greater Noida";
    document.getElementById("destination").value = "Varanasi";
    document.getElementById("days").value = 2;
    document.getElementById("tier").value = "Comfort";
    submitPlan(readForm());
  });
  document.getElementById("btn-print").addEventListener("click", () => window.print());
  document.getElementById("btn-copy").addEventListener("click", async () => {
    if (!currentPlan) return;
    try {
      await navigator.clipboard.writeText(summaryText(currentPlan));
      document.getElementById("revise-status").textContent = "Summary copied to the clipboard.";
    } catch (e) {
      document.getElementById("revise-status").textContent = "Copy did not work in this browser. Select the text on the page instead.";
    }
  });
});
