# Weather-Aware Truck Routing

**Plan a truck trip and get the safest of three routes, checkpoint by checkpoint.**
The app routes for a truck of your load, checks the forecast at each checkpoint for the hour the
truck will be there, and recommends a route by a strict safety order: No Travel miles, then
Severe, then High, then average risk, then drive time.
A 48-hour weather-risk heatmap with a time slider shows how conditions move along the trip.

- **Live app:** <https://weather-truck-routing-pied.vercel.app>
- **API docs:** <https://weather-truck-routing-api-gamma.vercel.app/api/docs/> (Swagger UI) · OpenAPI schema at <https://weather-truck-routing-api-gamma.vercel.app/api/schema/>
- **Demo links** (append to <https://weather-truck-routing-pied.vercel.app>, or to `http://localhost:5173` locally). They leave tomorrow at 8:00 AM origin time, so they never expire:
  - Live weather, Dallas → Denver:
    `/?from=Dallas%2C+TX%2C+USA&from_at=32.7767%2C-96.797&from_tz=America%2FChicago&to=Denver%2C+CO%2C+USA&to_at=39.7392%2C-104.9903&to_tz=America%2FDenver&load=42000&every=25`
  - Scenario, winter storm on I-80, Salt Lake City → Omaha:
    `/?from=Salt+Lake+City%2C+UT%2C+USA&from_at=40.7608%2C-111.891&from_tz=America%2FDenver&to=Omaha%2C+NE%2C+USA&to_at=41.2565%2C-95.9345&to_tz=America%2FChicago&load=30000&every=25&scenario=winter-storm-i80`
  - Scenario, plains winds, at 45,000 lb (try 25,000 lb to see the load rule switch off):
    `/?from=Dallas%2C+TX%2C+USA&from_at=32.7767%2C-96.797&from_tz=America%2FChicago&to=Denver%2C+CO%2C+USA&to_at=39.7392%2C-104.9903&to_tz=America%2FDenver&load=45000&every=25&scenario=high-wind-plains`
  - Departure advisor, passing thunderstorms (leave at 8 AM; the app suggests waiting 4 hours):
    `/?from=Dallas%2C+TX%2C+USA&from_at=32.7767%2C-96.797&from_tz=America%2FChicago&to=Denver%2C+CO%2C+USA&to_at=39.7392%2C-104.9903&to_tz=America%2FDenver&load=25000&every=25&scenario=passing-storm`

![Timeline slider and heatmap](docs/slider.gif)

> _GIF placeholder._ To record it: open the winter-storm demo link, then use a screen recorder
> such as ScreenToGif (Windows) or Kap (macOS) on the map area. Press ▶ on the timeline and let
> it play for about 8 s, hover the risk strip, then save as `docs/slider.gif` (under about 8 MB).

## Architecture

```mermaid
flowchart TB
  subgraph FE["React frontend (Vite, TypeScript)"]
    F1["features: trip-form · map · routes-panel · heatmap · timeline · scenario-picker"]
    F2["shared: API client (generated types) · ui (shadcn) · lib (colours, formatting) · store (zustand)"]
  end
  FE -- "JSON over REST" --> API
  subgraph BE["Django backend"]
    API["api/ · DRF views, serializers, errors, throttling, response cache"]
    APP["application/ · use cases: PlanTrip, BuildHeatmap, Autocomplete (async)"]
    DOM["domain/ · PURE: risk, checkpoints, ETA, scoring, ranking, alternatives, corridor, geo, ports"]
    INF["infrastructure/ · Stadia · Open-Meteo · scenario weather · cache · timezones · daily quotas"]
    API --> APP --> DOM
    INF --> DOM
  end
  INF -- "truck routing, place search" --> ST[(Stadia Maps)]
  INF -- "hourly forecast" --> OM[(Open-Meteo)]
  INF -- "cache, quotas, plans" --> RD[(Upstash Redis)]
```

Dependencies point inwards: the domain imports no Django, httpx or infrastructure, and
`backend/tests/test_architecture.py` enforces that. Adapters implement the domain's `Protocol`
ports, so every use case is tested with fakes and no network.

**Tech stack:**

- **Backend:** Python 3.12, Django 5.2, Django REST Framework, drf-spectacular, httpx (async),
  Redis cache (Upstash), timezonefinder, gunicorn.
- **Frontend:** React 18, TypeScript, Vite, MapLibre GL via react-map-gl, TanStack Query,
  Zustand, React Hook Form + Zod, Tailwind v4 + shadcn/ui.
- **Tests:** pytest, Hypothesis, respx, Vitest, Testing Library.

## How the recommendation works

**1. Checkpoints.** The app places a checkpoint every 10, 25 or 50 miles, plus one at the
destination. Each ETA is interpolated from the router's maneuver times. Each checkpoint takes the
forecast hour its ETA falls in: the ETA rounded up to the hour, because Open-Meteo's value at
hour T covers the hour before T.

**2. Risk per checkpoint.** The checkpoint gets the worst of its wind, rain and snow levels:

| Level     | Wind (mph, sustained) | Rain (in/hr)  | Snow (in/hr) |
| --------- | --------------------- | ------------- | ------------ |
| Low       | < 25                  | < 0.10        | < 0.5        |
| Moderate  | 25 – < 35             | 0.10 – < 0.25 | 0.5 – < 1.0  |
| High      | 35 – < 45             | 0.25 – < 0.50 | 1.0 – < 2.0  |
| Severe    | 45 – < 55             | 0.50 – 1.00   | 2.0 – 3.0    |
| No Travel | ≥ 55                  | > 1.00        | > 3.0        |

**3. Load rules (wind only).** Two rules raise the wind level for heavy loads:

- 45–54 mph with a load over 30,000 lb → **No Travel**
- 35–44 mph with a load over 40,000 lb → **Severe**

Exactly 30,000 or 40,000 lb doesn't trigger a rule.

**4. Miles per level.** Each stretch between two checkpoints counts at the worse of its two
levels, so the stretches add up exactly to the route length. Average risk is the
distance-weighted mean (Low = 0 … No Travel = 4).

**5. Ranking.** The order is strictly lexicographic; it is never a weighted score:
`(No Travel miles, Severe miles, High miles, average risk, duration)`. Miles are compared at
0.1 mi and average risk at 0.01. A full tie keeps the router's order.

**Worked example:**

| Route | Severe miles | High miles | Duration |
| ----- | ------------ | ---------- | -------- |
| A     | 50           | 0          | 10 h     |
| B     | 0            | 75         | 11 h     |
| C     | 0            | 25         | 12 h     |

A loses on Severe miles. B and C tie at 0 Severe, so High miles decide. **C wins** even though
it is the slowest: _"Route C recommended: 25 high miles vs 75 on Route B."_

## Local setup (no Docker)

Prerequisites: Python 3.12 with [uv](https://docs.astral.sh/uv/), and Node 20+ with
[pnpm](https://pnpm.io/).

```bash
git clone https://github.com/AyazKahloon/weather-truck-routing.git
cd weather-truck-routing
cp .env.example backend/.env     # then put your Stadia key in backend/.env
(cd backend && uv sync)
pnpm install
pnpm dev                         # API on :8000 and web on :5173
```

You don't need an Upstash account locally: with `UPSTASH_REDIS_URL` empty, the backend uses an
in-memory cache. The scenario weather modes work without any API key; live routing and place
search need `STADIA_MAPS_API_KEY`.

### Environment variables

| Name                                     | Where            | Purpose                                                                  |
| ---------------------------------------- | ---------------- | ------------------------------------------------------------------------ |
| `DJANGO_SECRET_KEY`                      | backend          | Django signing key                                                       |
| `DJANGO_DEBUG`                           | backend          | `false` in production                                                    |
| `ALLOWED_HOSTS`                          | backend          | comma-separated host names                                               |
| `CORS_ALLOWED_ORIGINS`                   | backend          | the frontend origin(s)                                                   |
| `STADIA_MAPS_API_KEY`                    | backend (secret) | truck routing and place search                                           |
| `UPSTASH_REDIS_URL`                      | backend (secret) | `rediss://` TCP URL; required when hosted, empty → in-memory cache       |
| `ROUTING_DAILY_CAP`, `GEOCODE_DAILY_CAP` | backend          | daily ceilings on Stadia calls                                           |
| `EMPTY_TRUCK_LB`                         | backend          | empty tractor-trailer weight added to the load for routing               |
| `OPEN_METEO_BASE_URL`                    | backend          | forecast API base URL                                                    |
| `NUM_PROXIES`                            | backend          | proxy hops in front of the app (1 on Vercel), for per-client rate limits |
| `LOG_LEVEL`                              | backend          | logging level                                                            |
| `WEB_CONCURRENCY`, `GUNICORN_THREADS`    | backend          | gunicorn workers and threads (defaults 2 and 8)                          |
| `VITE_API_BASE_URL`                      | frontend         | backend URL                                                              |
| `VITE_MAP_STYLE_URL`                     | frontend         | basemap style (default: OpenFreeMap Positron)                            |

## Tests

```bash
pnpm test           # backend pytest (with coverage) + frontend vitest
pnpm lint           # ruff, ruff format --check, mypy --strict, tsc, eslint, prettier --check
pnpm test:api       # backend only; the coverage table prints at the end
```

- **Backend:** 449 tests; 100% coverage of `domain/` and `application/` (99% overall).
  They include Hypothesis property tests: more wind, rain, snow or load never makes a checkpoint
  safer, and shuffling the input never changes the ranking.
- **Frontend:** 52 tests.
- **No test calls a real API:** they use fakes, respx and saved provider responses in
  `backend/tests/fixtures/`.

## Performance

Measured in Chrome with the laptop's integrated GPU; details and method are in
[docs/PERFORMANCE.md](docs/PERFORMANCE.md).

|                  | Pan the map   | Timeline playback | Slider drag   |
| ---------------- | ------------- | ----------------- | ------------- |
| CPU 1×           | 59.6–60.2 fps | 56.2–59.9 fps     | 59.6–59.7 fps |
| CPU 4× throttled | 9.1 fps       | 4.7–5.9 fps       | 6.4–7.4 fps   |

At 1×, the slider costs the same per frame as panning the map: p50 16.6 ms, no long tasks. The
4× target is not reached on this laptop because MapLibre's full WebGL redraw is the bottleneck.
Even an empty map pans at only about 26 fps at 4×. What keeps the slider cheap:

- **One layer per forecast hour,** cross-faded with `heatmap-opacity`. Swapping a data-driven
  `heatmap-weight` made MapLibre re-tile the source on every frame.
- **Map updates are applied imperatively**, through rAF and feature-state.
- **The heatmap is parsed in a Web Worker** above 50 KB.

| Request                                   | First call                                         | Identical repeat |
| ----------------------------------------- | -------------------------------------------------- | ---------------- |
| `POST /api/plan` (Salt Lake City → Omaha) | 2.8 s                                              | 24 ms            |
| `GET /api/heatmap/{id}`                   | 0.66 s                                             | 15 ms            |
| Heatmap payload                           | 26.8 KB JSON (235 points × 49 h), gzip on the wire |                  |

## Departure-time advisor

Each plan also asks: _would leaving later be safer?_ The backend re-scores departures +2, +4 …
+12 h from the forecast it already fetched; the routes stay the same and only the hour each
checkpoint is reached changes. It suggests the earliest departure whose winner **strictly**
beats the current one on the same ranking key, for example _"Leaving at Fri 12:00 PM avoids all
75 high miles (Route B)."_ "Use this time" re-plans the trip with that departure. The advisor
costs no extra routing calls and no extra weather locations (`domain/departure_advisor.py`;
a property test checks that it never suggests a worse key).

## Known limitations

- **Hours of Service are not modelled.** ETAs assume continuous driving with no mandatory rest
  breaks (D14).
- **No live traffic, road closures or chain laws.** Routing uses OpenStreetMap-based Valhalla
  truck costing. OSM's truck restrictions (weights, heights, hazmat) are only as complete as the
  map data.
- **Weather is a model forecast** (Open-Meteo, about 16 days ahead), not observed conditions or
  official warnings. Trips must finish within the forecast window.
- **The contiguous US only.**
- **Free hosting has cold starts.** After a few idle minutes, the first request to the backend
  takes a second or two longer while Vercel starts an instance (DECISIONS B30).
- **Alternatives:** when the router returns fewer than three distinct routes, detours are forced
  through via-points. On some trips only two routes are possible, and the app says so.

## What I'd do next

- **HOS-aware ETAs:** insert 30-minute breaks and 10-hour resets, and move checkpoint ETAs with
  them.
- **NWS alerts:** overlay official watches and warnings (high wind, winter storm) on the
  corridor.
- **Commercial truck routing for production,** such as PC\*Miler or HERE, plus live traffic and
  closures.
- **Advise on rest stops as well as departures,** once ETAs know about Hours of Service.

## More

- [DECISIONS.md](DECISIONS.md): every interpretation of the brief and every build decision, with
  reasons
- [docs/DEPLOY.md](docs/DEPLOY.md): free hosting on Vercel (backend and frontend) + Upstash
- [docs/PERFORMANCE.md](docs/PERFORMANCE.md): fps and API measurements
- [docs/REVIEW.md](docs/REVIEW.md): the independent review
- [LOOM_SCRIPT.md](LOOM_SCRIPT.md): the walkthrough video script
