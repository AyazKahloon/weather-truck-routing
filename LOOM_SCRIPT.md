# Loom script (about 7 minutes)

**Before recording:**

- Open the live app in a clean browser window at 1440×900, with no extensions in view.
- Open the repo in your editor with these files in tabs:
  - `backend/truckroute/domain/risk.py`
  - `backend/truckroute/domain/ranking.py`
  - `backend/tests/domain/test_risk.py`
  - `backend/tests/domain/test_ranking.py`
  - `DECISIONS.md`
- Run each demo trip once beforehand, so the recording shows cached, instant answers.

**Demo links** (from the README; append to the live URL):

- **Trip 1, live weather:** Dallas, TX → Denver, CO, 42,000 lb, every 25 mi
- **Trip 2, scenario "High winds on the plains":** Dallas → Denver, every 25 mi, recorded once
  at 25,000 lb and once at 45,000 lb
- **Trip 3, scenario "Winter storm on I-80":** Salt Lake City, UT → Omaha, NE, 30,000 lb,
  every 25 mi
- **Trip 4, scenario "Passing thunderstorms":** Dallas → Denver, 25,000 lb, leaving at 8:00 AM
  (the default in the README link)

---

## 0:00–0:30 · The result first

Open the **Trip 3** link. It plans on load.

> "This is a truck routing app that picks the safest of three routes. Salt Lake City to Omaha
> during a winter storm: it recommends Route C, _'0 No Travel miles vs 75 on Route A'_. Every dot
> is a checkpoint with its own forecast for the hour the truck will be there."

## 0:30–1:30 · Why the winner won

- Point at the **Why this route** table. The _No Travel miles_ row is marked **decided**.
  > "The ranking is strictly lexicographic, not a weighted score: No Travel miles first, then
  > Severe, then High, then average risk, then drive time. C is the slowest route, but it's
  > the only one that avoids No Travel conditions."
- Click a **purple checkpoint on Route A** near Laramie. The popup shows its local-time ETA, the
  wind, snow and rain readings, and the rule that fired.
  > "Each ETA is shown in that checkpoint's own time zone, and the popup says exactly which rule
  > decided the level."
- Point at the coloured bars on each route card: miles per risk level.

## 1:30–3:00 · Scenario mode and the load rule

- Open **Trip 2** at **25,000 lb**. Point at the High and Severe miles on the cards.
- Change the load to **45,000 lb** and click **Find the safest route**.
  > "Same winds, heavier truck. The brief's load rules apply: 45–54 mph above 30,000 lb is No
  > Travel, and 35–44 mph above 40,000 lb is Severe."
- Expected result, checked while writing this script:
  - At 25,000 lb, **Route B** wins with 0 No Travel and 150 High miles.
  - At 45,000 lb, Route B's windy stretches become **225 No Travel miles**, and **Route C** wins
    instead.

  Exact miles can shift slightly if Stadia's routes change.

- Mention that the scenarios are fixed, simulated weather systems, so the demo is repeatable
  whatever the real forecast is.

## 3:00–4:15 · Heatmap and time slider

- Back to **Trip 3**. Press **▶** on the forecast timeline.
  > "This is the weather risk around all three routes, hour by hour, for 48 hours from
  > departure. The storm moves east while the truck drives. You can see where it is at each
  > hour."
- Drag the slider by hand. Hover the **risk strip** under it: the matching checkpoint lights up
  on the map, and the other way round.
- Performance points:
  > "Nothing in React re-renders the map while sliding. Each forecast hour is its own heatmap
  > layer, and the slider cross-fades two of them with opacity, which only repaints. The first
  > version blended weights the way the spec said, and that made MapLibre re-tile the data on
  > every frame. I measured it, and now a slider frame costs the same as panning the map."

## 4:15–4:45 · Leave later?

Open **Trip 4**. A blue card appears under the recommendation:

> "Leaving at 12:00 PM avoids all 75 high miles."

Click **Use this time**. The trip re-plans at noon, the card disappears and all routes are
clear.

> "The advisor re-scores later departures from the forecast it already has, with no extra
> routing calls, and it only speaks up if the result is strictly better on the same ranking."

## 4:45–6:00 · Code tour

1. **`risk.py`:**
   > "The bands are data, not if-chains. Each edge and whether it's inclusive is written
   > once, and the same table produces the level and the explanation."
   - Show `LOAD_RULES` and `classify` (worst factor wins).
2. **`ranking.py`:**
   - Show `ranking_key`: a tuple, compared lexicographically, with miles rounded to 0.1.
   - Show `_deciding_criterion`, which writes the sentence.
3. **Tests:**
   - `test_risk.py`: the boundary table, with values just inside and outside every edge.
     > "Exactly 30,000 lb doesn't trigger the rule; 30,001 does."
   - The Hypothesis property tests: more wind, rain, snow or load never makes a spot safer, and
     shuffling the input never changes the winner.
   - Mention the architecture test: the domain can't import Django or httpx.

## 6:00–7:00 · Decisions and limitations

Open **DECISIONS.md**:

- D6: No Travel is compared before Severe, because the brief's list leaves it out.
- D5: each stretch counts at its worse endpoint.
- B5: the heatmap cap of 300 points, because of Open-Meteo's per-minute limit.
- B18: the heatmap time blending.

> "Known limitations: no Hours of Service breaks in the ETAs, no live traffic or chain laws,
> and OpenStreetMap truck data. Next I'd add HOS-aware ETAs, National Weather Service alerts and
> a departure-time advisor."

End on the map with the storm playing.
