# PROJECT_SPEC.md — Weather-Aware Truck Routing (Spotter Full-Stack Assessment)

> **For Claude Code:** This file is the single source of truth for this project. Read it fully before writing any code. Work through the phases in **Section 12** in order. Do not add features that are not in this spec. When the spec is ambiguous, follow **Section 4 (Decisions)**; if something is still unclear, stop and ask the user instead of guessing.

---

## 1. What we are building

A **React + Django** web app that helps a truck driver choose the **safest route** based on **weather, load weight and travel time**.

**User inputs**
- Origin and destination (text with autocomplete)
- Departure date/time (in the origin's local time)
- Load weight (lb)
- Checkpoint interval: 10 / 25 / 50 miles (default 25)

**The app must**
1. Generate **3 route options** using a routing API.
2. Place **checkpoints every 10 / 25 / 50 miles** along each route and compute the truck's **ETA** at each one.
3. Fetch weather at each checkpoint **for the hour the truck arrives there**.
4. Classify weather risk using the **risk table and load rules** (Section 5).
5. **Recommend the best route** using the priority order (Section 6).
6. Show **all routes, checkpoints, risk levels, ETAs and route summaries on a map**.
7. Show a **weather heatmap along the trip corridor** with a **0–48 hour slider**.

**Deliverables:** GitHub repo, hosted app, 5–10 min Loom walkthrough.

**Grading weights (optimise for these):**
- 40%: routes, weather, risk and recommendation logic → must be **correct and fully tested**
- 40%: UI, map and heatmap **smoothness and performance**
- 15%: code quality
- 5%: documentation and walkthrough

> The brief says: **"Prioritize correctness and clarity over extra features."** No auth, no user accounts, no saved trips, no dark-mode toggle, no AI chat.

---

## 2. Tech stack

### Backend
- Python **3.12**, **Django 5.x**, **Django REST Framework**
- `uv` for dependency management
- `httpx` (async) for external HTTP calls
- `polyline` (decode Valhalla/Stadia encoded polylines, **precision 6**)
- `timezonefinder` (offline lat/lon → IANA timezone)
- `drf-spectacular` (OpenAPI schema)
- `django-cors-headers`, `django-environ`
- Cache: **Upstash Redis** in production (Django `RedisCache` backend, `rediss://` URL); `LocMemCache` locally when no Redis URL is set
- Tests: `pytest`, `pytest-django`, `hypothesis`, `respx` (mock httpx), `pytest-cov`
- Lint/type: `ruff` (lint + format), `mypy --strict` on the `domain` and `application` packages

### Frontend
- **React 18 + Vite + TypeScript (strict)**
- **Tailwind CSS + shadcn/ui** (Radix primitives)
- **MapLibre GL** via `react-map-gl/maplibre`; base map **OpenFreeMap Positron** style
- **TanStack Query** (server state), **Zustand** (UI state)
- `react-hook-form` + `zod`
- `openapi-typescript` + `openapi-fetch` (types generated from the backend schema)
- `lucide-react` icons
- Tests: `vitest` + `@testing-library/react`
- Lint: `eslint`, `prettier`, `tsc --noEmit`

### External services
| Service | Purpose | Notes |
|---|---|---|
| **Stadia Maps Routing API** (Valhalla engine) | Truck routes + alternatives | `costing=truck`, `alternates=2`; API key (server-side only). Free plan: no card, 200,000 credits/month shared across Stadia APIs, no auto-billing on overage, non-commercial use only. Truck routes allowed up to 5,000 km straight-line |
| **Stadia Maps Geocoding / Autocomplete** | Place autocomplete and coordinates | Same key; restrict to USA |
| **Open-Meteo Forecast API** | Hourly wind, gusts, rain, showers, snowfall | No key. Free tier: <10,000 calls/day, <5,000/hour, <600/min. Multi-location requests count as more than one call, so **cache aggressively** |
| **OpenFreeMap** | Base map tiles | No key |
| **Upstash Redis** | Cache + rate-limit counters | `rediss://` (TLS) |
| **Vercel** / **Railway** | Hosting frontend / backend | Backend must not sleep |

> **All external API calls go through the Django backend.** The Stadia key must never appear in frontend code.
>
> **Verify against the official docs** before relying on any exact parameter name for Stadia Maps and Open-Meteo given in this spec. Write a small spike script in Phase 1 to confirm them.

---

## 3. Architecture

### 3.1 Principles
1. **Clean / hexagonal architecture.** The core logic (domain) is pure Python with **no Django, no HTTP, no I/O**. It is trivially unit-testable.
2. **Dependency direction:** `api → application → domain` and `infrastructure → domain`. The domain never imports from any other layer.
3. **Ports and adapters:** external services are hidden behind `Protocol` interfaces (ports) defined in the domain. Concrete Stadia / Open-Meteo / Scenario implementations (adapters) live in `infrastructure`.
4. **Wiring in one place:** a small `container.py` builds the concrete adapters from settings and injects them into use cases.
5. **Immutable value objects:** domain models are `@dataclass(frozen=True, slots=True)`.
6. **Units are explicit:** all domain values use miles, mph, inches/hour, seconds and **UTC** datetimes. Unit conversion happens only in adapters.
7. **Small functions, clear names, type hints everywhere, no magic numbers.** Thresholds live in one constants module.

### 3.2 Layer diagram
```
┌───────────────────────────── React frontend ─────────────────────────────┐
│ features/: trip-form · map · routes-panel · heatmap · scenario-picker    │
│ shared/: api client (generated types) · ui (shadcn) · lib (colors, fmt)  │
└──────────────────────────────────┬───────────────────────────────────────┘
                                   │ JSON (REST)
┌──────────────────────────────────▼───────────────────────────────────────┐
│ api/          DRF views, serializers, error handling, throttling         │
├──────────────────────────────────────────────────────────────────────────┤
│ application/  Use cases: PlanTrip, BuildHeatmap, Autocomplete            │
│               (orchestrate ports + domain; async)                        │
├──────────────────────────────────────────────────────────────────────────┤
│ domain/       PURE: models, risk classifier, checkpoints, ETA,           │
│               scoring, ranking, alternatives (dedup + via-points),       │
│               corridor grid, geo math, ports (Protocols)                 │
├──────────────────────────────────────────────────────────────────────────┤
│ infrastructure/ Stadia adapter · Open-Meteo adapter · Scenario weather   │
│               adapter · cache wrapper · timezone lookup · quota guard    │
└──────────────────────────────────────────────────────────────────────────┘
```

### 3.3 Repository layout
```
weather-truck-routing/
├── README.md
├── DECISIONS.md
├── PROJECT_SPEC.md                 # this file
├── package.json                    # root scripts: `pnpm dev`, `pnpm test`, `pnpm lint` (no Docker)
├── .github/workflows/ci.yml
├── .env.example
│
├── backend/
│   ├── pyproject.toml
│   ├── manage.py
│   ├── config/                     # Django project
│   │   ├── settings.py
│   │   ├── urls.py
│   │   └── asgi.py / wsgi.py
│   ├── truckroute/
│   │   ├── domain/                 # PURE — no Django imports allowed
│   │   │   ├── __init__.py
│   │   │   ├── constants.py        # all thresholds, defaults
│   │   │   ├── models.py           # value objects
│   │   │   ├── geo.py              # haversine, interpolation, offsets, point-to-line
│   │   │   ├── polyline_tools.py   # cumulative distance, simplify (Douglas–Peucker)
│   │   │   ├── checkpoints.py      # placement + ETA interpolation
│   │   │   ├── risk.py             # banding + load rules + aggregation
│   │   │   ├── scoring.py          # per-route risk miles + avg risk
│   │   │   ├── ranking.py          # lexicographic recommendation + reason text
│   │   │   ├── alternatives.py     # dedup + via-point generation
│   │   │   ├── corridor.py         # heatmap grid generation
│   │   │   ├── weather_time.py     # pick forecast hour for an ETA
│   │   │   ├── errors.py           # domain exceptions
│   │   │   └── ports.py            # Protocols: RoutingProvider, WeatherProvider, ...
│   │   ├── application/
│   │   │   ├── plan_trip.py        # PlanTripUseCase
│   │   │   ├── build_heatmap.py    # BuildHeatmapUseCase
│   │   │   ├── autocomplete.py     # AutocompleteUseCase
│   │   │   └── dto.py              # request/response DTOs
│   │   ├── infrastructure/
│   │   │   ├── stadia/
│   │   │   │   ├── routing.py      # StadiaRoutingProvider (Valhalla /route)
│   │   │   │   ├── geocoding.py    # StadiaGeocodingProvider (autocomplete)
│   │   │   │   └── mappers.py      # Valhalla JSON → domain models
│   │   │   ├── openmeteo/
│   │   │   │   ├── client.py       # OpenMeteoWeatherProvider (batched, chunked)
│   │   │   │   └── mappers.py
│   │   │   ├── scenario/
│   │   │   │   ├── provider.py     # ScenarioWeatherProvider (synthetic storms)
│   │   │   │   └── scenarios.py    # scenario definitions
│   │   │   ├── cache.py            # CachedWeatherProvider / CachedRoutingProvider decorators
│   │   │   ├── quota.py            # daily routing-API call cap (Redis counter)
│   │   │   ├── timezones.py        # TimezoneFinder wrapper
│   │   │   └── container.py        # dependency wiring
│   │   └── api/
│   │       ├── urls.py
│   │       ├── views.py
│   │       ├── serializers.py
│   │       ├── exceptions.py       # domain error → HTTP mapping
│   │       └── throttling.py
│   └── tests/
│       ├── domain/                 # unit + property tests (bulk of the tests)
│       ├── application/            # use cases with fake ports
│       ├── infrastructure/         # adapters with respx-mocked HTTP + recorded fixtures
│       ├── api/                    # endpoint tests
│       ├── fakes.py                # FakeRoutingProvider, FakeWeatherProvider
│       └── fixtures/               # recorded Stadia / Open-Meteo JSON
│
└── frontend/
    ├── package.json
    ├── vite.config.ts
    ├── index.html
    └── src/
        ├── main.tsx
        ├── app/                    # App.tsx, providers (QueryClient), layout
        ├── features/
        │   ├── trip-form/          # form, autocomplete, validation (zod)
        │   ├── map/                # MapView, layers (routes, checkpoints), popups
        │   ├── routes-panel/       # route cards, "why this route" table, risk strip
        │   ├── heatmap/            # heatmap layer + slider + play button
        │   └── scenario-picker/
        ├── shared/
        │   ├── api/                # openapi-fetch client + generated schema.d.ts
        │   ├── ui/                 # shadcn components
        │   ├── lib/                # riskColors.ts, format.ts, geo.ts
        │   └── store/              # zustand store (selectedRouteId, hoveredCheckpoint, sliderHour)
        └── test/
```

---

## 4. Decisions (spec interpretation) — copy into `DECISIONS.md`

These resolve ambiguities in the brief. Implement exactly as written and document them in `DECISIONS.md`.

| # | Topic | Decision | Reason |
|---|---|---|---|
| D1 | Band boundaries | Half-open bands `[lower, upper)` for all thresholds, except where the brief uses a strict `>` for No Travel (rain/snow), where the Severe band is inclusive of its upper value. See exact table in 5.1 | The brief's ranges overlap at the edges (e.g. 0.25 appears in Moderate and High) |
| D2 | Wind metric | Classify on **sustained wind** (`wind_speed_10m`). Show gusts in the UI as information only | The table says "Wind", not gusts |
| D3 | Rain metric | Rain rate = `rain + showers` (in/hr) for the forecast hour | Open-Meteo splits stratiform rain and convective showers; both are rain |
| D4 | Checkpoint level | Worst of wind level (after load rules), rain level and snow level | Any one dangerous condition makes the spot dangerous |
| D5 | Miles attribution | Each **segment** between two consecutive checkpoints gets the **worse** of its two endpoints' levels; its length counts toward that level | Conservative; segment lengths sum exactly to route length |
| D6 | No Travel in ranking | **No Travel miles are compared first**, before Severe miles | No Travel is worse than Severe; the brief's list omits it |
| D7 | Average risk | Distance-weighted mean of segment levels (Low=0 … No Travel=4), rounded to 2 decimals for comparison | Avoids float noise deciding ties |
| D8 | Forecast hour for an ETA | Use the hourly record whose timestamp `T` satisfies `T-1h < ETA ≤ T` (i.e. `T = ceil(ETA to hour)`) | Open-Meteo precipitation at `T` is the total over the preceding hour |
| D9 | Departure time | Entered in **origin local time**; backend converts to UTC with the origin's IANA timezone | Drivers think in local time |
| D10 | ETA display | Each checkpoint ETA is shown in **that checkpoint's local timezone** | Trips cross US time zones |
| D11 | Heatmap time axis | Slider hour 0 = **departure time**; range 0–48h | The trip is what matters, not "now" |
| D12 | Heatmap value | Same classifier as checkpoints, **including load rules**, giving levels 0–4 per point per hour | Heatmap and checkpoints agree |
| D13 | Forecast horizon | If any checkpoint ETA is beyond the available forecast, return a clear 422 error | No silent guessing |
| D14 | Hours of Service | ETAs **do not** include mandatory rest breaks (known limitation) | Out of scope; listed under "what I'd do next" |
| D15 | Getting 3 routes | Ask Stadia (Valhalla) for `alternates=2`; if fewer than 3 distinct routes come back, generate via-point detours (Section 7.6) | Providers don't guarantee alternatives |
| D16 | Coverage | Contiguous US only (validate origin/destination are inside the lower-48 bounding area and that a route exists) | Keeps demo predictable |
| D17 | Truck weight for routing | The user enters **load (cargo) weight**. Risk rules use the load weight exactly as the brief says. For routing restrictions, gross vehicle weight = `EMPTY_TRUCK_LB` (35,000 lb, typical empty tractor-trailer) + load, capped at 80,000 lb (US federal gross limit). Sent to Valhalla as `costing_options.truck.weight` in **metric tonnes** (`t = lb × 0.00045359237`) | Valhalla's weight means the whole vehicle, not just cargo |

---

## 5. Risk rules (domain/risk.py) — MUST be exact

### 5.1 Base bands
`RiskLevel` is an `IntEnum`: `LOW=0, MODERATE=1, HIGH=2, SEVERE=3, NO_TRAVEL=4`.

| Level | Wind (mph) | Rain (in/hr) | Snow (in/hr) |
|---|---|---|---|
| LOW | `w < 25` | `r < 0.10` | `s < 0.5` |
| MODERATE | `25 ≤ w < 35` | `0.10 ≤ r < 0.25` | `0.5 ≤ s < 1.0` |
| HIGH | `35 ≤ w < 45` | `0.25 ≤ r < 0.50` | `1.0 ≤ s < 2.0` |
| SEVERE | `45 ≤ w < 55` | `0.50 ≤ r ≤ 1.00` | `2.0 ≤ s ≤ 3.0` |
| NO_TRAVEL | `w ≥ 55` | `r > 1.00` | `s > 3.0` |

Negative or `None` inputs → raise `InvalidWeatherValue` (adapters must clean data first).

### 5.2 Load rules (applied to wind only)
```
if w >= 55:                         NO_TRAVEL   (any load)
elif 45 <= w < 55 and load > 30000: NO_TRAVEL
elif 35 <= w < 45 and load > 40000: SEVERE
else:                               base wind band
```
Weights are strict `>` (30,000 lb exactly stays SEVERE at 45–54 mph).

### 5.3 Checkpoint level
```
level = max(wind_level_with_load(w, load), rain_level(r), snow_level(s))
```
Also return **which factor(s) decided it**, e.g. `RiskExplanation(level=SEVERE, drivers=["wind+load"], rule="35–44 mph & >40,000 lb")`. The UI shows this in the checkpoint popup.

### 5.4 Suggested domain API
```python
def classify_wind(wind_mph: float, load_lb: float) -> RiskAssessment: ...
def classify_rain(rain_in_hr: float) -> RiskAssessment: ...
def classify_snow(snow_in_hr: float) -> RiskAssessment: ...
def classify(weather: WeatherSample, load_lb: float) -> CheckpointRisk: ...
```

---

## 6. Route recommendation (domain/ranking.py)

Per route, compute (domain/scoring.py):
- `no_travel_miles`, `severe_miles`, `high_miles`, `moderate_miles`, `low_miles`
- `avg_risk = Σ(segment_level × segment_miles) / total_miles`, rounded to 2 decimals
- `duration_s` (from the routing provider)

**Ranking key (lexicographic, smallest wins):**
```python
key = (no_travel_miles, severe_miles, high_miles, avg_risk, duration_s)
best = min(routes, key=key)
```
- Round miles to 0.1 for comparison.
- Ties after all keys → keep the routing provider's original order (stable sort).
- **Do not** use a weighted score. The brief defines a strict priority order.

**Reason text:** generate a one-sentence human explanation naming the first key that separated the winner from the runner-up, e.g.
`"Route B recommended: 0 severe miles vs 50 on Route A."`
or, if decided by time, `"All routes have equal risk; Route C is fastest (9h 40m)."`
If the winner itself has No Travel miles, add a warning: `"No route is fully safe: Route B still has 20 No Travel miles."`

---

## 7. Algorithms (all in `domain/`, all pure, all tested)

### 7.1 Geo math (geo.py)
- `haversine_miles(a: LatLon, b: LatLon) -> float` (Earth radius 3958.7613 mi)
- `interpolate(a, b, fraction) -> LatLon` (linear in lat/lon is fine for short segments)
- `offset_point(origin, bearing_deg, distance_mi) -> LatLon` (great-circle destination formula)
- `bearing(a, b) -> float`
- `distance_point_to_polyline_miles(p, polyline) -> float` (with bbox prefilter)

### 7.2 Polyline tools (polyline_tools.py)
- `cumulative_distances(points) -> list[float]` (miles, starts at 0, non-decreasing)
- `point_at_distance(points, cum, d) -> LatLon` using **binary search** (`bisect`) on `cum` and linear interpolation inside the segment
- `simplify(points, tolerance_mi) -> list[LatLon]` (**Douglas–Peucker**)

### 7.3 Checkpoint placement (checkpoints.py)
- Inputs: route geometry, interval (10/25/50 mi), span list (cumulative distance → cumulative duration)
- Place checkpoints at `0, interval, 2·interval, …` and **always at the destination** (if the last mark isn't already within 0.01 mi of it)
- Each checkpoint: `index, mile, lat, lon, eta_utc`
- Trips shorter than the interval → exactly 2 checkpoints (origin, destination)

### 7.4 ETA interpolation (checkpoints.py)
- Build monotonic arrays `cum_miles[]` and `cum_seconds[]` from the Valhalla **maneuvers** list: each maneuver has `length` (miles when `units=miles`), `time` (seconds) and `begin_shape_index`/`end_shape_index` into the decoded shape. Accumulate per maneuver; inside a maneuver, spread time in proportion to distance
- `eta = departure_utc + interp(mile, cum_miles, cum_seconds)` (piecewise-linear)

### 7.5 Weather time selection (weather_time.py)
- `forecast_hour_for(eta_utc) -> datetime` = ETA rounded **up** to the hour (D8); exact-hour ETAs map to themselves
- Raise `BeyondForecastHorizon` if outside the provider's returned range

### 7.6 Alternatives (alternatives.py)
1. Request `alternates=2` from the provider (Valhalla's parameter name).
2. **Deduplicate:** sample a candidate route every 1 mi; `overlap = fraction of samples within 0.5 mi of an existing route`. If `overlap > 0.8`, it's a duplicate.
3. If fewer than 3 distinct routes: generate via-points from the primary route:
   - Take the point at 50% of route distance; compute the bearing of the origin→destination line; offset **perpendicular** (±90°) by `d = clamp(0.12 × straight_line_miles, 15, 80)` miles.
   - Try left, then right; if still short, try at 33% and 66%.
   - Reject candidates whose duration > 1.5 × fastest route's duration (absurd detours) or for which routing fails.
4. Return at most 3 routes, labelled `A`, `B`, `C` in provider order (primary first). If 3 distinct routes can't be produced, return what exists and include a `notice` in the response.

### 7.7 Risk scoring (scoring.py)
- Segments between consecutive checkpoints; `segment_level = max(level[i], level[i+1])` (D5)
- Sum segment miles per level; compute `avg_risk`
- **Invariant:** sum of all level miles == route distance (± 0.01)

### 7.8 Corridor grid for the heatmap (corridor.py)
- Inputs: simplified route geometries (Douglas–Peucker, tolerance ~0.5 mi), buffer = 40 mi
- Grid spacing adapts to trip length so total points ≤ **300**: start at 0.15°, increase in 0.05° steps up to 0.8° (changed in Phase 5 from 1,200 / 0.5°: Open-Meteo's free-tier rate limit, see §8.3)
- Keep grid points whose distance to any route ≤ buffer
- Deduplicate with the same 0.1° rounding used for weather caching

### 7.9 Cache key rounding
- `round_coord(lat, lon) -> (round(lat, 1), round(lon, 1))`. Used to deduplicate weather lookups across checkpoints and routes.

---

## 8. External service adapters (infrastructure/)

### 8.1 Ports (domain/ports.py)
```python
class RoutingProvider(Protocol):
    async def get_routes(self, origin: LatLon, destination: LatLon, departure_utc: datetime,
                         load_lb: float, via: LatLon | None = None,
                         alternatives: int = 0) -> list[RawRoute]: ...

class GeocodingProvider(Protocol):
    async def suggest(self, query: str) -> list[PlaceSuggestion]: ...

class WeatherProvider(Protocol):
    async def hourly(self, points: Sequence[LatLon], start_utc: datetime,
                     hours: int) -> dict[LatLon, HourlySeries]: ...

class TimezoneLookup(Protocol):
    def tz_for(self, point: LatLon) -> str: ...
```
`RawRoute` contains: geometry (list of LatLon), distance_mi, duration_s, time profile (`cum_miles[]`, `cum_seconds[]`, built from Valhalla maneuvers).
The port takes `departure_utc`; the Stadia adapter converts it to the origin's local time for Valhalla's `date_time` (using `TimezoneLookup`).

### 8.2 Stadia Maps adapter (primary routing + autocomplete)
**Routing** (Valhalla API hosted by Stadia):
- Endpoint: `POST https://api.stadiamaps.com/route/v1?api_key=...` with a JSON body (verify in Phase 1):
  ```json
  {
    "locations": [{"lat": 32.7767, "lon": -96.797}, {"lat": 39.7392, "lon": -104.9903}],
    "costing": "truck",
    "costing_options": {"truck": {"weight": 35.4, "use_ferry": 0}},
    "alternates": 2,
    "units": "miles",
    "date_time": {"type": 1, "value": "2026-12-28T08:00"}
  }
  ```
  - `date_time.type = 1` means "depart at", given in the **origin's local time**, `YYYY-MM-DDTHH:MM`.
  - For a via-point detour (Section 7.6), send 3 locations with the middle one as `{"lat":…, "lon":…, "type": "through"}` and **no** `alternates` (Valhalla only supports alternates for 2-location requests).
- Response: `trip` = main route, `alternates[]` = extra routes (each has its own `trip`). Per trip, `trip.summary.length` (miles) and `trip.summary.time` (seconds); `trip.legs[].shape` is an encoded polyline at **precision 6**, decoded with `polyline.decode(shape, 6)` (returns `(lat, lon)` tuples); `trip.legs[].maneuvers[]` give `length`, `time`, `begin_shape_index`, `end_shape_index` for ETA interpolation (7.4).
- Multi-leg trips (via-points): concatenate legs' shapes (drop the duplicated join point) and maneuvers (offset shape indices).
- Errors: Valhalla returns an error code and message in JSON when no route exists, which becomes the domain error `NoRouteFound` (HTTP 404).

**Verified in Phase 1 (2026-12-24):**
- The request body above works as written. Response `trip` keys: `locations, legs, summary, status_message, status, units, language, warnings`; `alternates[]` items are `{"trip": {...}}`. The maneuvers' `length`/`time` sum exactly to `trip.summary`, and the last maneuver's `end_shape_index` equals the last decoded shape index.
- `trip.locations[]` echoes each location with `date_time` (local), `time_zone_name` and `time_zone_offset`.
- For long trips (Dallas→Denver included), `trip.warnings` contains code `402` ("Distance exceeded max_timedep_distance for depart_at, falling back to bidirectional A*"): the departure time is **ignored for routing**. Harmless: ETAs come from maneuver times.
- **Alternates depend on distance:** Dallas→Denver (≈850 mi) returns primary + 2 alternates; Los Angeles→New York (≈2,850 mi) returns **0 alternates**. Long trips rely entirely on the via-point fallback (7.6). In the LA→NY spike, the 50% detours were duplicates (overlap 0.82 / 0.89), 33%-left was distinct (0.42), and 66% left/right were distinct (0.60 / 0.55): up to ~6 extra routing calls per plan, so route caching and the daily cap matter.
- A middle location with `"type": "through"` returns a **single leg** (only `break` locations split legs). Leg concatenation is kept as a safety net. With 3 locations `alternates` returns 0, as expected.
- Errors come back as **HTTP 400** with `{"error_code": <int>, "error": "<message>", "status_code": 400, "status": "Bad Request"}` (e.g. code `154`, "Path distance exceeds the max distance limit: 5000000 meters"). The adapter maps a Valhalla error body to `NoRouteFound`.
- Dense shapes: ≈9,000–10,000 points per Dallas→Denver route, so display geometry must be simplified.

**Autocomplete:**
- Endpoint (verified): `GET https://api.stadiamaps.com/geocoding/v1/autocomplete` with `text=<query>`, `boundary.country=USA`, `size=5`, `api_key=...`. Each feature has `properties.label` (e.g. "Dallas, TX, USA") and `geometry.coordinates` as `[lon, lat]`. Map each feature to `{label, lat, lon}`.
- The v2 endpoint (`/geocoding/v2/autocomplete`) returns `geometry: null` (coordinates need a second place-details call), so **v1 is used**.
- Results include counties (e.g. "Dallas County, IA") alongside cities.

**Shared rules:**
- **Quota guard:** Redis counter `routing:calls:{YYYY-MM-DD}`; refuse once `ROUTING_DAILY_CAP` (default 300) is reached, returning 503 with a friendly message. Autocomplete gets its own cap `GEOCODE_DAILY_CAP` (default 2,000).
- Timeouts: 10 s; retry once on 5xx/timeouts with backoff. Send a `User-Agent` header naming the app.
- Attribution: show "© Stadia Maps, © OpenStreetMap contributors" in the map footer.

### 8.3 Open-Meteo adapter
- Endpoint: `GET https://api.open-meteo.com/v1/forecast`
- Params (verified in Phase 1): `latitude=a,b,c`, `longitude=x,y,z` (multi-location), `hourly=wind_speed_10m,wind_gusts_10m,rain,showers,snowfall`, `wind_speed_unit=mph`, `precipitation_unit=inch`, `timeformat=unixtime`, `timezone=GMT`, and `start_hour` / `end_hour` covering exactly the needed hours (see below; replaces `forecast_days`)
- **Confirm snowfall units** when `precipitation_unit=inch` (it should be inches; if it is cm, convert ×0.393701 in the mapper)
- **Verified in Phase 1 (2026-12-24):**
  - Snowfall **is in inches** with `precipitation_unit=inch` (`hourly_units.snowfall = "inch"`; it is `cm` only with `mm`). Wind units are reported as `"mp/h"`. No conversion needed.
  - Multiple locations → the response is a **JSON list** (one object per location, in request order); a single location → a **plain object**. The mapper must accept both.
  - `forecast_days` allows **0–16** (17 → HTTP 400). Instead of `forecast_days`, request only the needed window with `start_hour` / `end_hour` (`YYYY-MM-DDTHH:MM`, UTC with `timezone=GMT`, **both inclusive**: a 48 h window returns 49 values). `forecast_days` and a start/end window are mutually exclusive. Requesting less than 2 weeks also keeps each location counted as a single API call.
  - Beyond the horizon → **HTTP 400** `{"reason": "Parameter 'start_hour' is out of allowed range from … to …", "error": true}`; the adapter maps this to `BeyondForecastHorizon` (D13).
  - 50 locations × 49 hours in one request works (≈113 KB response).
- **Verified in Phase 5 (2026-12-24): rate limits.** The free tier counts **every location as one API call** and enforces about **600 calls per minute, 5,000 per hour and 10,000 per day**. Beyond the minute limit it answers **HTTP 429** `{"reason": "Minutely API request limit exceeded. Please try again in one minute.", "error": true}`. A 1,200-point heatmap (≈1,000 locations for Dallas→Denver) cannot be fetched in one minute, so the corridor cap is **300** (§7.8). Measured plan needs: Dallas→Denver 48 / 95 / 225 locations and LA→NY 122 / 245 / 567 at 50 / 25 / 10 mi checkpoints. A plan plus its heatmap fits one minute except LA→NY at 10 mi, where the heatmap may return a "busy, try again in a minute" error (HTTP 503). A 429 is not retried: retrying would only add to the count.
  - Timestamps are unix seconds at the top of each UTC hour.
- Chunk points into requests of ≤ 50 locations; run ≤ 4 requests concurrently
- Clean data: `None` → treat as 0 for precipitation, and as "missing" for wind (mark checkpoint `data_missing=True`, level computed from the remaining factors and flagged in the UI)

### 8.4 Scenario weather adapter (for demos and tests)
Implements `WeatherProvider` with **deterministic synthetic weather**: each scenario is a list of moving storm cells:
```python
StormCell(center_start=LatLon, velocity_mph=(east, north), radius_mi, peak_wind_mph, peak_rain_in_hr, peak_snow_in_hr, start_offset_h, duration_h)
```
Values fall off smoothly (e.g. Gaussian) from the cell centre. Background = calm. Scenarios:
1. `winter-storm-i80`: snow band across Wyoming/Nebraska
2. `high-wind-plains`: 40–58 mph winds in the plains (shows the load rules: try 25,000 vs 45,000 lb)
3. `texas-rain-band`: heavy rain moving east across Texas
4. `calm`: everything Low (shows the tie-break on time)

The routes still come from the routing provider (Stadia); only the weather is synthetic. Selected via an optional `scenario` field on requests. The UI labels it clearly ("Simulated weather").

### 8.5 Caching (infrastructure/cache.py)
Decorator classes wrapping the providers (same Protocol):
| Key | Value | TTL |
|---|---|---|
| `wx:v1:{lat1}:{lon1}:{yyyymmddhh_start}` | hourly series (compact lists) | 1 h |
| `geo:v1:{normalized query}` | suggestions | 30 days |
| `route:v1:{o}:{d}:{via}:{load_bucket_5k}:{depart_hour}` | raw routes | 6 h |
| `plan:v1:{plan_id}` | simplified geometries + departure + load (for heatmap) | 1 h |

- Use batched `get_many` / `set_many` (Upstash bills per command).
- Cache failures must **never** break a request: log and fall through to the provider.
- Never cache risk classification or ranking (cheap and rule-dependent).

---

## 9. API contract (api/)

All responses JSON. Errors: `{"error": {"code": "BEYOND_FORECAST", "message": "…"}}` with proper HTTP status (400 validation, 404 no route, 422 domain rule, 503 upstream/quota). Codes (Phase 5): `VALIDATION_ERROR`, `INVALID_REQUEST`, `UNKNOWN_SCENARIO` (400); `NO_ROUTE`, `PLAN_NOT_FOUND`, `NOT_FOUND` (404); `METHOD_NOT_ALLOWED` (405); `BEYOND_FORECAST`, `DOMAIN_RULE` (422); `THROTTLED` (429); `QUOTA_EXCEEDED`, `UPSTREAM_UNAVAILABLE` (503); `INTERNAL_ERROR` (500).

### `GET /api/places/suggest?q=dallas`
```json
{ "results": [ { "label": "Dallas, TX, United States", "lat": 32.7767, "lon": -96.797, "tz": "America/Chicago" } ] }
```

### `POST /api/plan`
Request:
```json
{
  "origin": { "lat": 32.7767, "lon": -96.797, "label": "Dallas, TX" },
  "destination": { "lat": 39.7392, "lon": -104.9903, "label": "Denver, CO" },
  "departure_local": "2026-12-28T08:00",
  "load_lb": 42000,
  "interval_mi": 25,
  "scenario": null
}
```
Response:
```json
{
  "plan_id": "c1f…",
  "departure_utc": "2026-12-28T14:00:00Z",
  "recommended_route_id": "B",
  "deciding_criterion": "severe_mi",
  "reason": "Route B recommended: 0 severe miles vs 50 on Route A.",
  "notice": null,
  "routes": [
    {
      "id": "A",
      "geometry": [[-96.797, 32.7767], "…"],
      "distance_mi": 795.2,
      "duration_s": 43200,
      "summary": {
        "no_travel_mi": 0, "severe_mi": 50.0, "high_mi": 0, "moderate_mi": 125.0, "low_mi": 620.2,
        "avg_risk": 0.41
      },
      "checkpoints": [
        {
          "index": 0, "mile": 0, "lat": 32.7767, "lon": -96.797,
          "eta_utc": "2026-12-28T14:00:00Z", "tz": "America/Chicago",
          "weather": { "wind_mph": 12.1, "gust_mph": 20.3, "rain_in_hr": 0.0, "snow_in_hr": 0.0 },
          "risk": { "level": "LOW", "drivers": [], "rule": null },
          "data_missing": false
        }
      ]
    }
  ],
  "heatmap": { "bbox": [-105.5, 32.0, -96.0, 40.2] }
}
```
- Geometry: GeoJSON order `[lon, lat]`, coordinates rounded to 5 decimals, simplified for display (Douglas-Peucker, 0.05 mi).
- `deciding_criterion` (added in Phase 5): the summary field that separated the winner from the runner-up (`no_travel_mi`, `severe_mi`, `high_mi`, `avg_risk`, `duration_s`), or `null` with a single route, so the WhyTable can highlight the deciding row without re-implementing the ranking. `notice` carries both the fewer-than-3-routes notice and the No Travel warning (§6).
- Validation: origin ≠ destination; load 1–80,000 lb; interval ∈ {10, 25, 50}; departure not more than 1 h in the past and within the forecast window.

### `GET /api/heatmap/{plan_id}`
```json
{
  "start_utc": "2026-12-28T14:00:00Z",
  "hours": 49,
  "points": [[-96.8, 32.8], "…"],
  "levels": [[0,0,1,2,"…49 values"], "…one row per point"]
}
```
- `levels` are integers 0–4 (D12). Payload target < 150 KB.
- Frontend requests this **in parallel** as soon as `plan_id` arrives.

### `GET /api/scenarios`
List of `{ id, name, description }`.

### `GET /api/schema/` (drf-spectacular) and `GET /api/health/`

### Throttling
- `/api/plan`: 20 requests/hour per IP; `/api/places/suggest`: 120/hour per IP (DRF throttles backed by the cache).

---

## 10. Frontend specification

### 10.1 Layout
```
┌──────────────┬──────────────────────────────────┬──────────────┐
│ Trip form    │                                  │ Route cards  │
│ (left panel) │               MAP                │ + "Why this  │
│              │                                  │   route"     │
├──────────────┴──────────────────────────────────┴──────────────┤
│ Heatmap slider ▶ 0h ─────●──────── 48h   "+14h · Tue 4:00 AM"   │
│ Risk strip for the selected route (mile 0 → end)               │
└────────────────────────────────────────────────────────────────┘
```
Mobile: full-screen map with a bottom sheet for the form/cards.

### 10.2 Components (by feature)
- **trip-form:** origin/destination autocomplete (debounce 250 ms, cancel stale requests), date+time input labelled with the origin timezone, load input, interval toggle (10/25/50), scenario picker, submit. Validation with zod.
- **map:** `MapView` (single MapLibre instance, never remounted), `RoutesLayer` (3 lines; recommended thicker and on top; non-selected dimmed), `CheckpointsLayer` (circles coloured by level), `CheckpointPopup` (ETA in local tz, wind/gust/rain/snow, level, rule explanation), `TruckMarker` (position on the selected route at the slider hour; optional, Phase 7).
- **routes-panel:** `RouteCard` (distance, duration, risk miles bar, avg risk, "Recommended" badge), `WhyTable` (side-by-side comparison with the deciding row highlighted), `RiskStrip` (horizontal bar of segment levels; hover highlights the checkpoint on the map).
- **heatmap:** `HeatmapLayer` + `HeatmapSlider` (Radix Slider, step 0.1 h, play/pause at ~2 h/s).

### 10.3 Risk colours (shared/lib/riskColors.ts), used everywhere
| Level | Colour | Label |
|---|---|---|
| LOW | `#22c55e` | Low |
| MODERATE | `#eab308` | Moderate |
| HIGH | `#f97316` | High |
| SEVERE | `#dc2626` | Severe |
| NO_TRAVEL | `#581c87` | No Travel |
Always pair colour with a text label or icon (accessibility).

### 10.4 Performance rules (MUST follow; 40% of the grade)
1. Create the map once; keep it in a ref. During slider/hover interactions update it **imperatively** (`setPaintProperty`, `setFeatureState`), not via React re-renders.
2. **Heatmap:** build one GeoJSON FeatureCollection once, with properties `h0 … h48`. On slider change, inside `requestAnimationFrame`, set:
   ```ts
   ["+", ["*", ["get", `h${h}`], 1 - f], ["*", ["get", `h${n}`], f]]
   ```
   as `heatmap-weight`, where `h = floor(hour)`, `n = min(h + 1, 48)`, `f = hour - h`. No refetch, no `setData` on slide.
   **Verified in Phase 7 (MapLibre 6.23):** changing a *data-driven* paint property such as this `heatmap-weight` makes MapLibre mark the whole source for `reload`, so the worker re-tiles the heatmap on every slider frame (`Style._updateLayer`; `setGlobalStateProperty` takes the same path). **Implemented instead:** one heatmap layer per forecast hour over the same source, each with the fixed weight `["get", "hN"]`; the slider cross-fades layers `h` and `h + 1` with `heatmap-opacity` = `sqrt(1 - f)` and `sqrt(f)` (`heatmap-opacity` is not data-driven, so it only repaints, and MapLibre skips drawing a heatmap layer whose opacity is 0). Same blend, same rAF and no-setData rules.
3. Hover/selection via `feature-state` (set `promoteId` on sources).
4. Define layer style objects as module-level constants (stable references).
5. Zustand selectors so components subscribe only to the slice they use; `React.memo` on cards and lists.
6. Progressive rendering: draw routes as grey lines immediately, then colour/checkpoints; request the heatmap in parallel.
7. Parse the heatmap payload in a **Web Worker** if it exceeds ~50 KB.
8. CSS animations: only `transform`/`opacity`; 150–300 ms; respect `prefers-reduced-motion`.
9. `fitBounds` to the routes with `duration: 800`.
10. WebGL unsupported → friendly fallback message.
11. Target: steady 60 fps while dragging the slider with Chrome CPU throttled 4×. Record the result in the README.
    **Measured in Phase 7:** at 1× the slider (drag and playback) holds 57–60 fps, the same as panning the map. On the development laptop (Intel UHD integrated GPU) 4× throttling brings *plain map panning* down to 9–26 fps, so 60 fps at 4× is not reachable there for any MapLibre frame; the slider frames cost the same as pan frames (numbers in the README).

### 10.5 State
- Server state: TanStack Query (`usePlanTrip` mutation, `useHeatmap(planId)`, `usePlaceSuggest(q)`).
- UI state (Zustand): `selectedRouteId`, `hoveredCheckpoint`, `sliderHour`, `isPlaying`.
- Shareable URLs: trip inputs mirrored into the query string; on load, a URL with inputs auto-runs the plan.

---

## 11. Testing strategy

**Target:** ≥ 95% line coverage on `domain/`; every rule in Sections 5–7 has explicit tests. Tests must never hit the network (use fakes and `respx`).

### 11.1 Risk classifier: table-driven boundary tests (`tests/domain/test_risk.py`)
Use `pytest.mark.parametrize`. Must include at least:

| Input | Expected |
|---|---|
| wind 24.99, load 10k | LOW |
| wind 25.0 | MODERATE |
| wind 34.99 | MODERATE |
| wind 35.0, load 40,000 | HIGH (not >40k) |
| wind 35.0, load 40,001 | SEVERE |
| wind 44.99, load 45,000 | SEVERE |
| wind 45.0, load 30,000 | SEVERE |
| wind 45.0, load 30,001 | NO_TRAVEL |
| wind 54.99, load 10,000 | SEVERE |
| wind 55.0, load 1 | NO_TRAVEL |
| rain 0.0999 | LOW |
| rain 0.10 | MODERATE |
| rain 0.25 | HIGH |
| rain 0.50 | SEVERE |
| rain 1.00 | SEVERE |
| rain 1.0001 | NO_TRAVEL |
| snow 0.49 | LOW |
| snow 0.5 | MODERATE |
| snow 1.0 | HIGH |
| snow 2.0 | SEVERE |
| snow 3.0 | SEVERE |
| snow 3.01 | NO_TRAVEL |
| wind LOW + rain HIGH + snow LOW | HIGH (max rule), drivers = ["rain"] |
| negative value | raises `InvalidWeatherValue` |

### 11.2 Property-based tests (`hypothesis`)
- Increasing wind / rain / snow **never decreases** the level.
- Increasing load **never decreases** the level.
- Level is always within 0–4.
- Ranking is **order-independent**: shuffling input routes yields the same winner (ties broken by original ID order, so use distinct IDs and assert on the key).
- Scoring invariant: the sum of level miles equals route distance (±0.01).
- Checkpoints: miles strictly increasing, first = 0, last = route length, ETAs non-decreasing.

### 11.3 Other domain tests
- `test_geo.py`: haversine known distances (e.g. Dallas→Denver ≈ 663 mi straight line, within 1%); offset point round-trip.
- `test_polyline_tools.py`: binary-search placement on a synthetic straight line; Douglas–Peucker keeps endpoints and reduces points.
- `test_checkpoints.py`: intervals 10/25/50; short trip (< interval); destination always included; ETA interpolation with uneven speeds (fast highway span + slow city span).
- `test_weather_time.py`: 10:00 → 10:00; 10:01 → 11:00; beyond horizon → error.
- `test_scoring.py`: hand-computed example routes.
- `test_ranking.py`: each priority level decides correctly (one test per rule: No Travel, Severe, High, avg risk, duration); the worked example (A: 50 severe/10h, B: 75 high/11h, C: 25 high/12h → **C**); reason text content; warning when the winner has No Travel miles.
- `test_alternatives.py`: duplicate detection (identical, 90% overlap, 50% overlap); via-point offset on the correct side and distance; clamping (15–80 mi); detour rejection (>1.5× duration).
- `test_corridor.py`: point count ≤ 300; all points within buffer; spacing grows with trip length.

### 11.4 Application tests (fakes)
- `PlanTripUseCase` with `FakeRoutingProvider` (returns 1, 2 or 3 routes) and `FakeWeatherProvider`: returns 3 routes when possible, uses vias when needed, recommendation correct end to end, weather requested once per unique rounded coordinate.
- Scenario provider determinism: same input → same output.

### 11.5 Infrastructure tests
- Stadia mapper: recorded fixture JSON → `RawRoute` (polyline6 decoded, maneuvers → cumulative miles/seconds, multi-leg concatenation correct, alternates parsed).
- Open-Meteo mapper: recorded multi-location fixture → `HourlySeries`; `None` handling; unit check.
- Chunking: 120 points → 3 requests of ≤ 50.
- Cache decorator: hit avoids the provider call; cache exception falls through.
- Quota guard: blocks after the cap.

### 11.6 API tests
- `POST /api/plan` validation errors (400), happy path with fakes (200 + schema shape), beyond-forecast (422), quota exceeded (503).
- `GET /api/heatmap/{id}`: unknown id → 404.

### 11.7 Frontend tests (keep small, high value)
- `riskColors` mapping; formatters (duration, local-time ETA).
- Trip form validation messages.
- `WhyTable` highlights the deciding row.

---

## 12. Implementation phases (do in order; commit after each)

Each phase ends with: all tests passing, `ruff` + `mypy` + `tsc` + `eslint` clean, and a conventional commit (`feat:`, `test:`, `chore:` …).

### Phase 0: Scaffolding + GitHub repo
- **GitHub repo (do this first):**
  1. Check that the GitHub CLI is installed and logged in: `gh auth status`. If it isn't, ask the user to run `gh auth login` (never ask for or handle tokens or passwords yourself).
  2. Confirm with the user before creating it: name `weather-truck-routing`, owner **`AyazKahloon`**, visibility **public** (reviewers need access; if the user prefers private, they must add the reviewers as collaborators).
  3. `git init -b main` in the project root, add a `.gitignore` (Python, Node, `.env`, `.venv`, `node_modules`, `dist`, coverage files), make the first commit.
  4. `gh repo create AyazKahloon/weather-truck-routing --public --source=. --remote=origin --push --description "Weather-aware truck routing: React + Django"`
  5. Verify with `gh repo view AyazKahloon/weather-truck-routing --web` (or print the URL).
  6. After that, **push to `origin main` at the end of every phase** so the history shows steady progress.
- Monorepo layout from 3.3; `uv` backend with Django + DRF; Vite React TS frontend with Tailwind + shadcn; pre-commit hooks; GitHub Actions CI (backend: ruff, mypy, pytest with coverage; frontend: tsc, eslint, vitest, build); `.env.example`; root scripts to run both apps with one command (root `package.json` using `concurrently`: `pnpm dev` starts Django on :8000 and Vite on :5173; also `pnpm test`, `pnpm lint`); `/api/health/`.
- **No Docker anywhere** (no Dockerfile, no docker-compose, no container-based CI steps). Local dev runs natively: backend with `uv`, frontend with `pnpm`.
- **Done when:** the repo exists at `github.com/AyazKahloon/weather-truck-routing`; CI is green on an empty app; `pnpm dev` from the repo root starts both apps natively.

### Phase 1: API spike (scripts only, not production code)
- `scripts/spike_stadia.py`: Dallas→Denver and Los Angeles→New York with `costing=truck`, `alternates=2`; print how many routes come back for each, confirm the request/response shape, maneuver fields, polyline6 decoding, the via-point (`type: through`) request, and the autocomplete endpoint.
- **Decision gate:** Stadia is the only routing provider. If truck alternates come back short, the via-point fallback (7.6) fills the gap. If Stadia truck routing fails outright (errors, or long US routes rejected), **stop and report to the user**. Do not add another provider yourself.
- `scripts/spike_openmeteo.py`: 3-location request; confirm the response shape for multi-location, units (mph, inch, snowfall unit), unixtime.
- Save the responses as fixtures in `tests/fixtures/`.
- Update Section 8 of this file if any parameter differs.
- **Done when:** both scripts work and fixtures are saved.

### Phase 2: Domain core (TDD: write tests first)
- `constants.py`, `models.py`, `risk.py`, `scoring.py`, `ranking.py` with all tests from 11.1–11.3.
- **Done when:** ≥ 95% coverage on these modules; all property tests pass.

### Phase 3: Domain geometry
- `geo.py`, `polyline_tools.py`, `checkpoints.py`, `weather_time.py`, `alternatives.py`, `corridor.py` with tests.

### Phase 4: Adapters
- Stadia routing + autocomplete, Open-Meteo, Scenario provider, cache decorators, quota guard, timezone lookup, container wiring. Tests from 11.5.

### Phase 5: Use cases + API
- `PlanTripUseCase`, `BuildHeatmapUseCase`, `AutocompleteUseCase`; DRF views/serializers; error mapping; throttling; drf-spectacular schema. Tests from 11.4 and 11.6.
- **Done when:** `POST /api/plan` works end to end against real APIs locally, and against fakes in tests.

### Phase 6: Frontend core
- Generate API types from the schema (`openapi-typescript`). Trip form, map with routes + checkpoints + popups, route cards, WhyTable, recommendation badge, loading skeletons, error states, shareable URL.

### Phase 7: Heatmap + smoothness
- Heatmap layer, slider with hour blending, play button, risk strip, linked hover, optional truck marker. Apply every rule in 10.4. Profile and record the FPS.

### Phase 8: Deploy
> **Changed 2026-12-25 (owner's decision, DECISIONS B30):** no paid Railway plan. The backend is
> deployed for free as a second Vercel project (Django on Vercel's Python runtime, `backend/vercel.json`),
> with Upstash Redis required. "Must not sleep" becomes "no long wake-ups": cold starts of a second or
> two instead. See `docs/DEPLOY.md`. The Railway text below is kept as the original plan.

- Backend on Railway using its native Python build (Railpack/Nixpacks from `pyproject.toml`, **no Dockerfile**), started with gunicorn + uvicorn workers for async views, Upstash Redis in the **same region**, frontend on Vercel. CORS limited to the frontend origin. Set up an uptime monitor.
- Verify on a fresh browser and on a phone.

### Phase 9: Docs
- `README.md`: live link, demo link with a pre-filled trip, GIF of the slider, 3-line summary, architecture diagram (from 3.2), local setup without Docker (install Python 3.12 + uv and Node + pnpm, copy `.env.example` to `.env`, then `uv sync` in `backend/`, `pnpm install`, `pnpm dev`; works without an Upstash account thanks to the LocMemCache fallback), env vars, how to run tests, performance numbers (slider fps, `/api/plan` cold vs cached), known limitations, "what I'd do next" (Hours of Service, live traffic/closures, chain laws, NWS alerts).
- `DECISIONS.md` from Section 4.
- Loom outline (for the user to record): result first (30 s) → why the winner won → scenario mode with load 25k vs 45k → slider/heatmap → code tour of `risk.py`, `ranking.py`, tests → decisions and limitations.

### Phase 10 (only if everything above is done and polished): Departure-time advisor
- Re-run scoring for departures +0…+12 h (in 2 h steps) using the already-fetched forecast; show "Leaving at 2 PM avoids all 38 severe miles." Ask the user before starting this phase.

---

## 13. Coding standards

### Python
- Type hints on everything; `mypy --strict` passes for `domain/` and `application/`.
- `ruff` rules: E, F, I, B, UP, SIM, N, RUF; line length 100.
- Domain models: `@dataclass(frozen=True, slots=True)`; enums for levels.
- No Django imports in `domain/` (add a test that asserts this by scanning the imports).
- No bare `except`; domain errors subclass `DomainError`.
- Logging with the standard `logging` module (structured: include `plan_id`); never log API keys.
- Functions ≤ ~40 lines; descriptive names (`severe_miles`, not `sm`).
- Docstrings on public functions explaining **why**, not just what.

### TypeScript / React
- `strict: true`; no `any`.
- Feature folders own their components, hooks and tests.
- Components ≤ ~150 lines; extract hooks for logic.
- No inline object/array literals passed to map layers (stable refs).
- All API types come from the generated schema; never hand-write response types.

### Git
- Repo: `github.com/AyazKahloon/weather-truck-routing`, default branch `main`.
- Conventional commits; small focused commits; push at the end of every phase.
- No secrets committed (`.env` in `.gitignore`). Before every push, check that no API keys or Redis URLs are in tracked files (`git grep -nE "api_key=[A-Za-z0-9]|rediss://|STADIA_MAPS_API_KEY=.+|UPSTASH_REDIS_URL=.+"`).
- Never force-push to `main`.

---

## 14. Environment variables (`.env.example`)
```
# backend
DJANGO_SECRET_KEY=change-me
DJANGO_DEBUG=true
ALLOWED_HOSTS=localhost,127.0.0.1
CORS_ALLOWED_ORIGINS=http://localhost:5173
STADIA_MAPS_API_KEY=
ROUTING_DAILY_CAP=300
GEOCODE_DAILY_CAP=2000
EMPTY_TRUCK_LB=35000
UPSTASH_REDIS_URL=            # rediss://default:<token>@<host>:6379 (TCP/TLS URL, not the REST URL); empty → LocMemCache
OPEN_METEO_BASE_URL=https://api.open-meteo.com/v1
LOG_LEVEL=INFO

# frontend
VITE_API_BASE_URL=http://localhost:8000
VITE_MAP_STYLE_URL=https://tiles.openfreemap.org/styles/positron
```

---

## 15. Definition of done (final checklist)

- [ ] 3 routes shown (or a clear notice if fewer are possible)
- [ ] Checkpoints at 10/25/50 mi with risk level + local-time ETA
- [ ] Risk classification matches Section 5 exactly (boundary tests pass)
- [ ] Recommendation follows Section 6; reason text shown
- [ ] Route summaries + WhyTable
- [ ] Heatmap along the corridor with a smooth 0–48 h slider (hour blending, play button)
- [ ] Scenario mode works (shows Severe / No Travel and the load-rule effect)
- [ ] Cross-country trip (Los Angeles → New York) works: time zones, batching, no crashes
- [ ] Errors handled: no route, beyond forecast, upstream down, quota reached
- [ ] Public repo at `github.com/AyazKahloon/weather-truck-routing` with clean history
- [ ] CI green; domain coverage ≥ 95%; property tests pass
- [ ] Hosted frontend + backend live, backend doesn't sleep
- [ ] README + DECISIONS.md complete with performance numbers
- [ ] Stadia key and Upstash URL only on the server; rate limits + daily caps active

---

## 16. Rules for Claude Code

**Credentials status:** the user already has `STADIA_MAPS_API_KEY` and `UPSTASH_REDIS_URL` and will put them in `backend/.env` themselves. Never print, log, echo or commit their values; read them only through settings. Tests must never use them (tests run with `LocMemCache` and fake providers).

**Work order:** the user will give you the prompts from **Section 17** one at a time. Do only what the current prompt asks, then stop and report.


1. Follow the phases in order. Do not start a phase until the previous one meets its "Done when".
2. In `domain/`, write the tests **first** (TDD), then the implementation.
3. Never call real external APIs in tests. Use fakes, `respx` and fixtures.
4. Do not add features, libraries or services not listed here without asking the user. **Never use Docker** (no Dockerfiles, compose files or container images), including for deployment: Railway and Vercel build directly from the repo.
5. If an external API behaves differently from this spec, update the spec section and tell the user.
6. After each phase, summarise briefly: what was done, test count, coverage, anything that needs the user's input (e.g. API keys).
7. Keep the code simple and readable. Prefer clarity over cleverness.

---

## 17. Claude Code prompts (paste one at a time, in order)

**How to use this section (for the user)**
1. Put `PROJECT_SPEC.md` in the empty project folder.
2. Put your keys in `backend/.env` yourself (never paste them into the chat):
   ```
   DJANGO_SECRET_KEY=...
   STADIA_MAPS_API_KEY=...
   UPSTASH_REDIS_URL=rediss://...
   ```
3. Start Claude Code in that folder and paste **one prompt at a time**, in order.
4. After each prompt, read Claude Code's report. Check that the quality gate passed and the commit was pushed, then paste the next prompt.
5. If Claude Code asks you a question, answer it before moving on.

Every prompt ends with the same **Quality gate** (defined once below). Claude Code must not report a step as done unless it passes.

---

### The quality gate (applies to every prompt)

> **Quality gate (must all pass before you report done):**
> - All tests pass (`pnpm test` from the repo root, i.e. backend pytest + frontend vitest).
> - `ruff check` and `ruff format --check` clean; `mypy --strict` clean on `truckroute/domain` and `truckroute/application`.
> - Frontend: `tsc --noEmit`, `eslint` and `prettier --check` clean (once the frontend exists).
> - No `TODO`, commented-out code, `print()` debugging, `any` types or unused code left behind.
> - No secrets in tracked files: run the `git grep` check from Spec §13 (Git).
> - Code follows Spec §3 (architecture) and §13 (coding standards): the domain stays pure, functions are small, names are descriptive, type hints are everywhere, and docstrings explain *why*.
> - Commit with a conventional commit message and `git push origin main`.
> - Report: what you built, files changed, test count, coverage for `domain/` (when relevant), any deviation from the spec and why, and anything you need from me.

---

### Prompt 1: Read the spec and confirm the plan

```
Read PROJECT_SPEC.md completely. Do not write any code yet.

Then reply with:
1. A 5–8 line summary of what we are building and how it will be graded.
2. The architecture in your own words (layers, dependency direction, ports/adapters).
3. Any part of the spec you find ambiguous, contradictory or risky, with your proposed resolution.
4. Confirmation that you will follow §16 (Rules for Claude Code): phases in order, TDD for the
   domain, no Docker, no extra features or libraries without asking, never print or commit secrets.

Wait for my answer before doing anything else.
```

---

### Prompt 2: Phase 0: repo, scaffolding, tooling, CI

```
Do Phase 0 from PROJECT_SPEC.md §12 ("Scaffolding + GitHub repo").

Steps:
1. Run `gh auth status`. If I'm not logged in, stop and tell me to run `gh auth login`.
2. Ask me to confirm: repo `AyazKahloon/weather-truck-routing`, public. Wait for my yes.
3. git init (branch main), .gitignore (Python, Node, .env*, .venv, node_modules, dist, coverage),
   first commit, then `gh repo create AyazKahloon/weather-truck-routing --public --source=. --remote=origin --push`.
4. Scaffold exactly the layout in §3.3 (empty packages with __init__.py where needed):
   - backend: uv project, Python 3.12, Django 5 + DRF, django-environ, django-cors-headers,
     drf-spectacular; config/ project; truckroute/ with domain/, application/, infrastructure/,
     api/ packages; settings read from backend/.env via django-environ; CACHES uses RedisCache
     when UPSTASH_REDIS_URL is set, otherwise LocMemCache; GET /api/health/ returns {"status":"ok"}.
   - dev tools: pytest, pytest-django, pytest-cov, hypothesis, respx, ruff, mypy, django-stubs.
     Configure ruff (rules from §13, line length 100), mypy strict for domain/ and application/,
     pytest (testpaths, DJANGO_SETTINGS_MODULE, coverage settings).
   - frontend: Vite + React 18 + TypeScript strict, Tailwind, shadcn/ui initialised, eslint,
     prettier, vitest + Testing Library. Placeholder App that calls /api/health/ and shows the result.
   - root package.json with `concurrently`: `pnpm dev` (Django :8000 + Vite :5173),
     `pnpm test`, `pnpm lint`.
   - pre-commit hooks (ruff, prettier, eslint).
   - .env.example exactly as §14 (no real values).
   - GitHub Actions CI (.github/workflows/ci.yml) as described in Phase 0, with no Docker.
   - A test that fails if any module in truckroute/domain imports django or httpx (architecture guard).
5. Make sure PROJECT_SPEC.md is committed in the repo root.

Done when: the repo exists on GitHub, CI is green, and `pnpm dev` starts both apps natively.

Apply the quality gate from Section 17.
```

---

### Prompt 3: Phase 1: API spike (Stadia + Open-Meteo)

```
Do Phase 1 from PROJECT_SPEC.md §12. These are throwaway exploration scripts in backend/scripts/,
not production code, but keep them tidy.

1. scripts/spike_stadia.py (reads STADIA_MAPS_API_KEY from backend/.env, never prints it):
   - Truck route Dallas, TX → Denver, CO and Los Angeles, CA → New York, NY with costing=truck,
     alternates=2, units=miles, date_time type 1. Print: number of routes returned, distance and
     time of each, number of maneuvers, first maneuver's fields.
   - One via-point request (3 locations, middle one type "through") and confirm it works.
   - Decode one shape with polyline precision 6 and print the first/last points (sanity check vs
     origin/destination).
   - Autocomplete for "dallas" restricted to the USA: find the correct current endpoint (v1 or v2)
     and print the top 3 labels with coordinates.
2. scripts/spike_openmeteo.py:
   - One multi-location request (3 points) with the hourly variables and units from §8.3. Confirm
     the response shape for multiple locations, units (mph, inch), whether snowfall is in inches
     with precipitation_unit=inch, unixtime format, and the max forecast_days.
3. Save trimmed but realistic responses as fixtures in backend/tests/fixtures/
   (stadia_route_dallas_denver.json, stadia_route_via.json, stadia_autocomplete.json,
   openmeteo_multi.json). Make sure no API key appears in any saved file or URL.
4. Update PROJECT_SPEC.md §8 with any parameter or field that differs from reality, and list the
   changes in your report.
5. Apply the decision gate in Phase 1. If Stadia truck routing fails, stop and tell me.

Apply the quality gate from Section 17 (lint/format apply to scripts too).
```

---

### Prompt 4: Phase 2: domain core: risk, scoring, ranking (TDD)

```
Do Phase 2 from PROJECT_SPEC.md §12. Strict TDD: write the tests first, run them and show they
fail, then implement until they pass.

Implement in truckroute/domain/:
- constants.py: every threshold from §5 and every default from §6/§7. No magic numbers elsewhere.
- models.py: frozen, slotted dataclasses: LatLon, WeatherSample, RiskLevel (IntEnum),
  RiskAssessment / CheckpointRisk (level + drivers + rule text), Checkpoint, Segment, RouteSummary,
  ScoredRoute, Recommendation. Validate inputs in __post_init__ where it makes sense.
- errors.py: DomainError base + InvalidWeatherValue, BeyondForecastHorizon, NoRouteFound, etc.
- risk.py: classify_wind (with load rules), classify_rain, classify_snow, classify. Exact boundaries
  from §5.1/§5.2 and decision D1, with the explanation (which factor and which rule decided it).
- scoring.py: segments between consecutive checkpoints using D5, miles per level, avg_risk (D7).
- ranking.py: lexicographic recommendation (§6, D6), stable tie-breaking, reason text and No-Travel
  warning exactly as described.

Tests (tests/domain/): every case in §11.1 as parametrized tests; the property tests in §11.2 that
apply to these modules (monotonic in wind/rain/snow/load, level range, ranking order-independence,
miles-sum invariant); and the ranking tests in §11.3, including the worked example (C wins).

Done when: coverage for these modules is ≥ 95% and every property test passes.

Apply the quality gate from Section 17.
```

---

### Prompt 5: Phase 3: domain geometry: checkpoints, ETA, alternatives, corridor (TDD)

```
Do Phase 3 from PROJECT_SPEC.md §12, TDD as before.

Implement in truckroute/domain/:
- geo.py (§7.1): haversine_miles, interpolate, offset_point (great-circle), bearing,
  distance_point_to_polyline_miles (with a bbox prefilter).
- polyline_tools.py (§7.2): cumulative_distances, point_at_distance (bisect + linear
  interpolation), simplify (Douglas–Peucker, iterative or with safe recursion depth).
- checkpoints.py (§7.3, §7.4): place checkpoints at the interval plus the destination; build the
  time profile from maneuver-level cumulative miles/seconds; ETA by piecewise-linear interpolation.
- weather_time.py (§7.5, D8): forecast hour = ETA rounded up to the hour; horizon check.
- alternatives.py (§7.6): overlap-based dedup, via-point generation (perpendicular offset, clamp
  15–80 mi, left/right, then 33%/66%), detour rejection (> 1.5× fastest), labelling A/B/C.
  Keep this pure: it produces candidate via-points and judges candidate routes; it must not call
  any provider.
- corridor.py (§7.8): adaptive grid ≤ 300 points within a 40 mi buffer of simplified routes.
- A round_coord helper (§7.9).

Tests: everything in §11.3 for these modules plus the property tests from §11.2 for checkpoints
(miles strictly increasing, first = 0, last = length, ETAs non-decreasing). Use small synthetic
polylines with hand-checkable answers. Include the uneven-speed ETA test.

Done when: overall domain coverage is ≥ 95% and the architecture guard test still passes.

Apply the quality gate from Section 17.
```

---

### Prompt 6: Phase 4: infrastructure adapters

```
Do Phase 4 from PROJECT_SPEC.md §12.

1. domain/ports.py: the Protocols from §8.1 (RoutingProvider, GeocodingProvider, WeatherProvider,
   TimezoneLookup), if not already created.
2. infrastructure/stadia/: StadiaRoutingProvider (async httpx; request body per §8.2 as verified in
   Phase 1; alternates for 2-location requests; through-via for detours; polyline6 decoding;
   multi-leg concatenation; maneuvers → time profile; error → NoRouteFound) and
   StadiaGeocodingProvider (autocomplete restricted to USA). Mappers kept separate from HTTP code.
3. infrastructure/openmeteo/: OpenMeteoWeatherProvider: chunks of ≤ 50 points, ≤ 4 concurrent
   requests, units per §8.3, rain = rain + showers (D3), None handling, mapper separate.
4. infrastructure/scenario/: ScenarioWeatherProvider with the 4 deterministic storm-cell scenarios
   in §8.4 (Gaussian falloff, moving cells).
5. infrastructure/cache.py: CachedWeatherProvider and CachedRoutingProvider decorators with the
   keys/TTLs in §8.5, batched get_many/set_many, and cache errors logged then falling through.
6. infrastructure/quota.py: daily caps for routing and geocoding (§8.2) using the cache backend.
7. infrastructure/timezones.py: TimezoneFinder wrapper (single shared instance).
8. infrastructure/container.py: builds everything from settings; the only place that knows about
   concrete classes.
Shared: one httpx.AsyncClient per provider with 10 s timeouts and one retry with backoff on
5xx/timeout, plus a User-Agent header. The API key is passed as a query param from settings and
never logged (redact URLs in logs).

Tests (§11.5): mappers against the Phase 1 fixtures; chunking (120 points → 3 requests); retry
behaviour; cache hit skips the provider; cache exception falls through; quota blocks after the cap;
scenario determinism. All HTTP mocked with respx. No real network.

Apply the quality gate from Section 17.
```

---

### Prompt 7: Phase 5: use cases and REST API

```
Do Phase 5 from PROJECT_SPEC.md §12.

1. application/dto.py: request/response DTOs (frozen dataclasses).
2. application/plan_trip.py: PlanTripUseCase:
   validate → resolve origin timezone → departure local → UTC (D9) → get routes (alternates)
   → fill up to 3 distinct routes via alternatives.py + via-point requests → checkpoints + ETAs
   → collect unique rounded coordinates across all routes → ONE batched weather fetch
   (via the cached provider) → classify → score → rank → per-checkpoint local tz (D10)
   → store the plan in cache under plan_id (§8.5) → return the response DTO.
   Choose the weather provider per request (real vs scenario).
3. application/build_heatmap.py: BuildHeatmapUseCase: load the plan → corridor grid → batched
   weather for 49 hours from departure (D11) → classify per point per hour with the load (D12)
   → compact integer matrix.
4. application/autocomplete.py: AutocompleteUseCase.
5. api/: serializers with the validation rules in §9, views for every endpoint in §9 (async where
   it helps), domain-error → HTTP mapping with the {"error": {code, message}} shape, throttles from
   §9, drf-spectacular schema at /api/schema/, CORS restricted to CORS_ALLOWED_ORIGINS.
6. Response JSON exactly as in §9 (GeoJSON [lon, lat], coordinates rounded to 5 decimals, display
   geometry simplified).

Tests: §11.4 (use cases with FakeRoutingProvider/FakeWeatherProvider in tests/fakes.py, including
the 1/2/3-routes-returned cases and "weather requested once per unique rounded coordinate") and
§11.6 (API status codes and response shape).

Then run the app locally against the real APIs (using my .env) for Dallas → Denver and
Los Angeles → New York, and report the number of routes, the recommendation, the reason, and the
response time cold vs cached. Never print the keys.

Apply the quality gate from Section 17.
```

---

### Prompt 8: Phase 6: frontend core

```
Do Phase 6 from PROJECT_SPEC.md §12. Follow §10 exactly.

1. Generate API types from /api/schema/ with openapi-typescript into src/shared/api/schema.d.ts,
   add a `pnpm gen:api` script, and use openapi-fetch for a typed client. No hand-written
   response types.
2. Providers: TanStack Query client; Zustand store (selectedRouteId, hoveredCheckpoint,
   sliderHour, isPlaying) with selector hooks.
3. features/trip-form: origin/destination autocomplete (250 ms debounce, stale requests cancelled),
   departure date+time labelled with the origin timezone, load input, 10/25/50 toggle, scenario
   picker, zod validation with clear messages, submit → usePlanTrip mutation.
4. features/map: a single MapLibre map (OpenFreeMap Positron style from env), never remounted;
   RoutesLayer (recommended route on top and thicker, others dimmed, hover/selection via
   feature-state with promoteId); CheckpointsLayer coloured by level; CheckpointPopup (local-time
   ETA, wind/gust/rain/snow, level, rule explanation); fitBounds with an 800 ms duration;
   attribution "© Stadia Maps, © OpenStreetMap contributors"; WebGL fallback message.
5. features/routes-panel: RouteCard (distance, duration, stacked risk-miles bar, avg risk,
   Recommended badge), WhyTable with the deciding row highlighted, reason text, No-Travel warning.
6. shared/lib: riskColors.ts (§10.3, colour always paired with a label), formatters (duration,
   miles, local-time ETA using Intl with the checkpoint tz).
7. Layout from §10.1, responsive (bottom sheet on mobile), skeleton loaders, error states for
   every API error code, shareable URL (inputs in the query string; auto-run on load).
8. Layer style objects as module-level constants; React.memo on cards and lists.

Tests (§11.7): riskColors, formatters, form validation, WhyTable highlighting.

Apply the quality gate from Section 17.
```

---

### Prompt 9: Phase 7: heatmap and smoothness

```
Do Phase 7 from PROJECT_SPEC.md §12. Every rule in §10.4 is mandatory.

1. useHeatmap(planId): fetched in parallel as soon as plan_id arrives; parse in a Web Worker when
   the payload is > ~50 KB; build ONE FeatureCollection with properties h0…h48 (and promoteId).
2. HeatmapLayer: MapLibre heatmap layer, opacity and colour ramp matched to the risk colours,
   placed below the route and checkpoint layers.
3. HeatmapSlider: Radix slider 0–48 h, step 0.1; the label shows "+14.3h · Tue 4:18 AM CST"
   (origin tz); play/pause at ~2 h/s; keyboard accessible; respects prefers-reduced-motion.
4. Slider updates go through requestAnimationFrame and set the blended heatmap-weight expression
   from §10.4 rule 2 imperatively on the map ref. No React re-render of the map, no setData,
   no refetch while sliding.
5. RiskStrip under the map for the selected route; hovering a segment highlights the checkpoint on
   the map and vice versa (feature-state).
6. Optional TruckMarker: the selected route's position at the slider hour (interpolated on the
   checkpoint ETAs).
7. Progressive rendering: grey route lines immediately, then colours/checkpoints, then the heatmap.
8. Profile with Chrome DevTools at 4× CPU throttling while dragging and while playing. Fix anything
   below a steady 60 fps (or explain the bottleneck). Record the numbers for the README.

Apply the quality gate from Section 17.
```

---

### Prompt 10: Independent review (no new features)

```
Act as a strict senior reviewer who has NOT seen this code before. Review the whole repository
against PROJECT_SPEC.md (especially §3, §4, §5, §6, §7, §10.4, §11, §13). Do not add features.

1. Correctness: re-derive every risk boundary, load rule and ranking key from the spec and compare
   them to the code and tests. Look for off-by-one boundaries, unit mistakes (mph, inches, miles,
   tonnes, UTC vs local), timezone bugs, and float comparison issues.
2. Architecture: any domain module importing infrastructure/Django/httpx, logic in views, or
   duplicated logic between the backend and frontend.
3. Tests: missing cases from §11, weak assertions, tests that test mocks instead of behaviour,
   non-deterministic tests.
4. Performance: React re-renders during slider/hover (check with React DevTools Profiler), unstable
   layer objects, oversized payloads, N+1 or unbatched API/cache calls.
5. Code quality: naming, function length, dead code, error handling, logging, type safety.
6. Security: secrets handling, CORS, throttling, quota caps, input validation.

Write the findings as a prioritised list (critical / important / minor) with file:line references.
Then fix every critical and important item, each with a test where applicable.

Apply the quality gate from Section 17.
```

---

### Prompt 11: Phase 8: deployment

```
Do Phase 8 from PROJECT_SPEC.md §12. No Docker.

1. Backend for Railway: production settings (DEBUG off, ALLOWED_HOSTS/CORS from env, secure
   headers, whitenoise only if needed for the schema/admin), gunicorn with uvicorn workers,
   a start command and a health check path (/api/health/), Python 3.12 pinned, built natively
   from pyproject.toml. Add the exact Railway settings (root dir, build/start commands, variables
   to set) to the README.
2. Frontend for Vercel: root dir `frontend`, build command, output dir, VITE_API_BASE_URL pointing
   to the Railway URL, SPA rewrites so shareable URLs work.
3. Write step-by-step instructions for ME to: create the Railway service from the GitHub repo,
   pick the same region as my Upstash database, paste DJANGO_SECRET_KEY, STADIA_MAPS_API_KEY and
   UPSTASH_REDIS_URL into Railway Variables myself, import the repo into Vercel, then set
   CORS_ALLOWED_ORIGINS to the Vercel URL. Do not ask me to paste secrets to you.
4. After I tell you both URLs: smoke-test the live app (health, Dallas → Denver, LA → New York,
   one scenario, the heatmap), check that the backend doesn't sleep, and suggest a free uptime
   monitor setup.

Apply the quality gate from Section 17.
```

---

### Prompt 12: Phase 9: documentation

```
Do Phase 9 from PROJECT_SPEC.md §12.

1. README.md: live link; a one-click demo link with a pre-filled trip (and one with a scenario);
   placeholder for a slider GIF (tell me how to record it); a 3-line summary; the architecture
   diagram (§3.2) as Mermaid; tech stack; local setup without Docker; env vars table (names only);
   how to run the tests and see coverage; a performance section with the measured numbers (slider
   fps at 4× throttling, /api/plan cold vs cached, heatmap payload size); a "How the recommendation
   works" section (risk table, load rules, lexicographic ranking with the worked example); known
   limitations (HOS, traffic, closures, chain laws, OSM data quality); what I'd do next
   (HOS-aware ETAs, NWS alerts, PC*Miler for production truck routing, live traffic).
2. DECISIONS.md: every decision from §4 with its reason, plus any decision made during the build.
3. A LOOM_SCRIPT.md for me: a 7-minute script following the outline in Phase 9, with exact demo
   inputs (trips, loads 25,000 vs 45,000 lb, which scenario) and the files to show.
4. Make sure the API docs at /api/schema/ render and are linked from the README.

Apply the quality gate from Section 17.
```

---

### Prompt 13: Final verification against the Definition of Done

```
Go through PROJECT_SPEC.md §15 (Definition of done) item by item. For each item, prove it:
run the relevant test or command, or check the live app, and paste the evidence (short output or
what you observed). Mark each one ✅ or ❌.

Also:
- Run the full test suite with coverage and report the domain coverage.
- Check the repo on GitHub: clean history, CI green, no secrets (run the git grep check), README
  renders correctly.
- Open the live app on a fresh browser profile and on a mobile viewport; report any issue.

Fix every ❌, then re-run this checklist until everything is ✅.

Apply the quality gate from Section 17.
```

---

### Prompt 14 (optional, only if everything is ✅): departure-time advisor

```
Do Phase 10 from PROJECT_SPEC.md §12, keeping the same quality bar.

- Pure domain function: given the already-fetched forecasts and the routes, re-run checkpoint ETAs,
  classification, scoring and ranking for departures +0…+12 h in 2 h steps (no new routing calls;
  only fetch extra weather hours if missing, through the cache).
- Return the best alternative departure if it strictly improves the ranking key, with a reason
  ("Leaving at 2 PM avoids all 38 severe miles on Route A").
- Show it as a small suggestion card in the routes panel with a "Use this time" button.
- Full tests (domain property: never suggests a worse key than the current departure).

Update README and DECISIONS.md. Apply the quality gate from Section 17.
```
