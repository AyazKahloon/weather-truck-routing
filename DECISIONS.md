# Decisions

Part 1 resolves ambiguities in the brief (PROJECT_SPEC.md §4). Part 2 lists the decisions made
during the build, usually because a real API or library behaved differently from what the spec
assumed. Each one is backed by tests or measurements.

## Part 1: Interpreting the brief

| #   | Topic                    | Decision                                                                                                                                                                     | Reason                                                                           |
| --- | ------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------- |
| D1  | Band boundaries          | Half-open bands `[lower, upper)` for every threshold, except where the brief uses a strict `>` for No Travel (rain and snow); there the Severe band includes its upper value | The brief's ranges overlap at the edges (0.25 appears in both Moderate and High) |
| D2  | Wind metric              | Classify on **sustained wind** (`wind_speed_10m`); show gusts as information only                                                                                            | The table says "Wind", not gusts                                                 |
| D3  | Rain metric              | Rain rate = `rain + showers` (in/hr)                                                                                                                                         | Open-Meteo splits stratiform rain and convective showers; both are rain          |
| D4  | Checkpoint level         | Worst of the wind level (after load rules), the rain level and the snow level                                                                                                | Any one dangerous condition makes the spot dangerous                             |
| D5  | Miles attribution        | Each stretch between two consecutive checkpoints takes the **worse** of its two levels                                                                                       | Conservative, and the stretches add up exactly to the route length               |
| D6  | No Travel in ranking     | No Travel miles are compared **first**, before Severe miles                                                                                                                  | No Travel is worse than Severe; the brief's list leaves it out                   |
| D7  | Average risk             | Distance-weighted mean of segment levels (Low = 0 … No Travel = 4), rounded to 2 decimals for comparison                                                                     | Float noise must not decide a tie                                                |
| D8  | Forecast hour for an ETA | The record at `T = ceil(ETA to the hour)`                                                                                                                                    | Open-Meteo precipitation at `T` is the total over the hour before `T`            |
| D9  | Departure time           | Entered in **origin local time**; the backend converts it with the origin's IANA timezone                                                                                    | Drivers think in local time                                                      |
| D10 | ETA display              | Each checkpoint ETA is shown in **that checkpoint's** timezone                                                                                                               | Trips cross US time zones                                                        |
| D11 | Heatmap time axis        | Slider hour 0 = departure; range 0–48 h                                                                                                                                      | The trip matters, not "now"                                                      |
| D12 | Heatmap value            | Same classifier as the checkpoints, **load rules included**                                                                                                                  | The heatmap and the route cards always agree                                     |
| D13 | Forecast horizon         | A checkpoint ETA beyond the forecast is a clear 422 error                                                                                                                    | No silent guessing                                                               |
| D14 | Hours of Service         | ETAs do **not** include mandatory rest breaks                                                                                                                                | Out of scope; listed under "what I'd do next"                                    |
| D15 | Three routes             | Ask for `alternates=2`; if fewer than 3 distinct routes come back, force via-point detours (§7.6)                                                                            | Routers don't guarantee alternatives                                             |
| D16 | Coverage                 | Contiguous US only                                                                                                                                                           | Keeps the demo predictable                                                       |
| D17 | Truck weight for routing | Risk rules use the **load** weight, as the brief says. Routing uses gross weight = 35,000 lb empty truck + load, capped at 80,000 lb, in metric tonnes                       | Valhalla's weight is the whole vehicle, not the cargo                            |

## Part 2: Decisions made during the build

### External APIs (verified against the real services in Phase 1 and Phase 5)

- **B1 · Valhalla's parameter is `alternates`, not `alternatives`.** The spec's §7.6 was
  corrected.
- **B2 · Place search uses Stadia autocomplete v1, not v2.** v1 returns the label and the
  coordinates in one call. v2 returns no coordinates, so it would need a second call for every
  pick.
- **B3 · Open-Meteo is asked only for the hours the trip needs** (`start_hour`/`end_hour`), not
  `forecast_days`. This makes the response smaller. A date past the forecast returns HTTP 400,
  which the adapter maps to the "beyond forecast" error.
- **B4 · The adapter refuses any unit other than mph and inches.** Centimetres can then never be
  read as inches, even if the provider changes a default.
- **B5 · The heatmap is capped at 300 points (the spec said 1,200).** The free tier allows about
  600 location-calls a minute and 5,000 an hour, and each heatmap point counts as one call. A
  1,200-point heatmap needed about 1,000 locations, more than a whole minute's allowance, so
  every real heatmap failed. At 300 points the grid coarsens to 0.25–0.8°, and a plan plus its
  heatmap fit in one minute for most trips. _(Chosen by the project owner.)_
- **B6 · A 429 from Open-Meteo is not retried.** The user sees "busy, try again in a minute",
  because retrying straight away only uses up more of the limit.
- **B7 · Stadia timeouts are retried once.** Cross-country detour requests occasionally take
  more than 10 s, and one retry recovered every time in testing.

### Domain and API

- **B8 · The route letter is the final ranking key.** Letters are assigned in the router's order,
  so a full tie keeps that order (§6), and the result never depends on how the list arrives.
- **B9 · The "fastest" reason says "All routes have equal risk" only when that is true.**
  Otherwise it reads "same risk as Route A but faster (9h 30m vs 10h 0m)".
- **B10 · The plan response adds a `deciding_criterion` field.** The "Why this route" table
  highlights the row that decided, without re-implementing the ranking in the browser.
- **B11 · Missing wind is not treated as calm.** The level comes from rain and snow, and the
  checkpoint is flagged so the UI can say the wind reading is unavailable.
- **B12 · Daylight-saving nights resolve deterministically.** A local time that doesn't exist on
  the spring-forward night is read with the standard-time offset, so the truck leaves at 03:30,
  never early. An ambiguous autumn time takes its first occurrence. Both are tested.
- **B13 · The spec's error names are kept** (`InvalidWeatherValue`, `NoRouteFound`, …), and the
  linter's "Error suffix" rule (N818) is switched off.
- **B14 · Place suggestions include the place's timezone.** The departure field can then say
  whose local time it is (D9) before any plan exists.

### Caching and limits

- **B15 · A 10-minute response cache sits in front of `/api/plan` and `/api/heatmap`.** A cached
  plan still cost about 3 s of CPU, because every route was decoded and simplified again. An
  identical repeat (a shared link, a demo, "Try again") now takes 24 ms. The cache fails open
  when Redis is down. Stored plans live 1 hour, so a cached `plan_id` always resolves.
- **B16 · The local in-memory cache holds 20,000 entries (Django's default is 300).** One
  cross-country trip stores about 550 weather cells, so the default evicted a trip at once.
  Production uses Redis.
- **B17 · Daily-quota counters fail open.** If Redis can't be reached, requests are allowed
  rather than blocking the app. A request rejected at the cap still increments the counter,
  which keeps the counter a single atomic increment.

### Frontend and performance

- **B18 · Heatmap time blending is done with opacity, not weight.** The spec's §10.4 rule 2
  blends two hours inside `heatmap-weight`. In MapLibre 6 any change to a data-driven paint
  property reloads the source, so the worker re-tiled the heatmap on every slider frame. Instead,
  each forecast hour is its own heatmap layer over the same source with a fixed weight, and the
  slider cross-fades layers _h_ and _h + 1_ with `heatmap-opacity` (`√(1 − f)` and `√f`, which
  keeps the combined shade steady between hours). Opacity is not data-driven, so it only
  repaints, and layers at opacity 0 are skipped entirely.
- **B19 · The slider re-renders in tenths of an hour.** Playback moves the hour every frame; the
  selector rounds to the 0.1 h the slider shows, while the heatmap and the truck follow the exact
  hour.
- **B20 · The frosted-glass panels stay.** Dropping `backdrop-filter` while the map moves was
  measured A/B at 4× throttling and made no difference.
- **B21 · Shared links may leave out `depart`.** The trip then leaves at the form's default
  (tomorrow 8:00 AM at the origin), so a demo link written once never expires.
- **B22 · The spec's risk colours are kept, with redundant encoding.** Green against yellow, and
  yellow against orange, are hard to separate for colour-blind users. Every level also has its
  own icon and label, and checkpoint dots grow with risk.
- **B23 · Libraries added beyond §2:** `@hookform/resolvers` connects React Hook Form to Zod, and
  `@types/geojson` is type definitions only.

### Tooling and deployment

- **B24 · React 18 is pinned** (new Vite projects start on 19), as the spec says. **TypeScript
  6.0** is used instead of 7, because the ESLint TypeScript plugin did not support 7 yet.
- **B25 · Tests use their own settings** (`config/settings_test.py`): always the in-memory cache
  and a fake Stadia key, so no test can touch real credentials.
- **B26 · gunicorn uses threaded WSGI workers (`gthread`), not uvicorn ASGI workers.** The DRF
  views are synchronous wrappers around async use cases. Under ASGI, Django runs every
  synchronous view on one shared thread per worker, so a 30-second cross-country plan would block
  every other request. With `gthread`, each request gets its own thread and event loop.
- **B27 · No HTTPS redirect in the app.** The host's edge forces HTTPS (Vercel; Railway too, whose
  internal health check uses plain HTTP). HSTS, the proxy SSL header, nosniff and X-Frame-Options are on when
  `DEBUG` is off.

### Departure-time advisor (Phase 10)

- **B28 · The departure-time advisor (Phase 10) is a pure domain function.** It reuses the
  classifier, scoring and ranking. A later departure is suggested only if its winner's key
  (without the route-letter tiebreak) is strictly smaller, and the earliest such offset wins, so
  it never says "wait" for nothing. The plan fetches up to 12 spare forecast hours for the same
  locations (fewer near the forecast end), so the advisor needs no extra routing or weather
  requests.
- **B29 · A fifth scenario, "Passing thunderstorms", is clock-anchored.** The four spec scenarios
  are timed from the departure, so their storms look the same whenever the trip leaves. That
  makes them unable to show a departure advisor: re-planning later brings the storm back with
  it. The new scenario counts its hours from midnight UTC instead (severe storms north-west of
  Dallas from about 5 AM to noon Central time), so leaving later really does miss them.

### Free hosting

- **B30 · Hosted for free on Vercel instead of Railway** (the owner's decision: no paid plan).
  The backend is a second Vercel project; Vercel's Python runtime serves Django through
  `config/wsgi.py`. Consequences: (1) Upstash Redis becomes required, because instances share no
  memory and the heatmap looks its plan up by id; settings refuse to start on Vercel without it.
  (2) `ASGI_APPLICATION` was removed, because Vercel serves it in preference to WSGI and B26
  rules ASGI out. (3) "Must not sleep" (spec §2) becomes "no long wake-ups": an idle backend
  cold-starts in a second or two, not the tens of seconds of a sleeping free server, so no
  keep-alive pinger is needed. `railway.json` and `gunicorn.conf.py` remain for an optional
  always-on host.
