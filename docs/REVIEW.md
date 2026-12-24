# Independent review (Prompt 10)

Reviewed the whole repository against PROJECT_SPEC.md §3, §4, §5, §6, §7, §10.4, §11 and §13
after Phase 7. Nothing critical was found. Items are listed by priority with what was done.

## Critical

None.

## Important (fixed)

1. **The heatmap re-tiled its source on every slider frame** (`frontend/src/features/heatmap/HeatmapLayer.tsx`).
   The §10.4 rule 2 expression makes `heatmap-weight` data-driven, and MapLibre 6 reloads the
   source whenever a data-driven paint property changes. Fixed in Phase 7: one layer per forecast
   hour, cross-faded with `heatmap-opacity`. Tests are in `heatmapData.test.ts`
   (`hourOpacities`), and the spec is updated.
2. **An identical repeat plan cost about 3 s of CPU** (`backend/truckroute/api/views.py`). Every
   route was decoded, measured and simplified again. Fixed: a 10-minute response cache for plan
   and heatmap responses, which fails open when the cache is down
   (`truckroute/api/response_cache.py`, 4 tests). Stored plans live 1 hour, so a cached `plan_id`
   always resolves.
3. **No test covered departures on daylight-saving nights**
   (`backend/truckroute/application/plan_trip.py:_departure_utc`). The behaviour was deterministic
   but unspecified. Added tests: a local time that doesn't exist on the spring-forward night is
   read with the standard-time offset, so the truck leaves at 03:30 and never early. An ambiguous
   autumn time takes its first occurrence.
4. **The slider re-rendered 60 times a second during playback**
   (`frontend/src/features/heatmap/HeatmapSlider.tsx`). Its selector now rounds to the tenths it
   displays.

## Verified correct (no change)

- **Risk bands (§5.1):** every edge and inclusivity matches the spec. That covers wind
  `<25/<35/<45/<55/≥55`, rain `<0.10/<0.25/<0.50/≤1.00/>1.00` and snow
  `<0.5/<1.0/<2.0/≤3.0/>3.0`. The boundary tests include values just inside each edge.
- **Load rules (§5.2):** strict `>` on both weights; they apply to wind only and only escalate.
- **Ranking (§6):** strict lexicographic order; miles compared at 0.1 and average risk at 0.01;
  a full tie keeps the provider order (route ids are assigned in that order).
- **Forecast hour (§7.5, D8):** the ETA is rounded up to the hour. The heatmap starts at the
  rounded-up departure hour, so heatmap hour *h* is the D8 hour for "departure + *h*". The
  frontend measures slider time from the exact departure.
- **Units:** Open-Meteo is requested in mph and inches, and the adapter refuses any other unit.
  Stadia is requested in miles.
- **Architecture:** `tests/test_architecture.py` enforces the import direction. The domain imports
  no Django, httpx or infrastructure.
- **Security:**
  - the Stadia key is read only through settings, and httpx URL logging is silenced because the
    key is a query parameter
  - CORS and hosts come from env; `DEBUG` defaults to off
  - throttles: 20 plans and 120 suggestions per hour per client
  - daily caps on routing and geocoding, and every input is validated with bounds and lengths

## Minor (accepted, documented)

- **The frontend repeats the D5 segment rule** (`frontend/src/features/timeline/routeTimeline.ts`,
  `riskSegments`): each stretch takes the worse of its two checkpoint levels. It is used only to
  draw the risk strip. The route totals and the ranking come from the backend.
- **The spec's risk colours do not separate well for colour-blind users** (green against yellow,
  yellow against orange). The colours are fixed by the spec, so every level also has its own icon
  and label, and dots grow with risk.
- **`MapView.tsx` is the longest component (about 300 lines).** It holds the imperative map wiring
  in one place on purpose: readiness, progressive reveal, selection and hover.
- **60 fps at 4× CPU throttling is not reached on the development laptop.** Plain map panning
  doesn't reach it either; see `docs/PERFORMANCE.md`.
