# Performance measurements (Phase 7)

Measured on the development laptop: Windows 10, Intel UHD Graphics (integrated, Direct3D 11 via
ANGLE), Chrome headless with the real GPU, 1440×900, device pixel ratio 1. Trip: Salt Lake City →
Omaha, 25-mile checkpoints, `winter-storm-i80` scenario, three routes, 235 heatmap points × 49 hours.
The harness counts `requestAnimationFrame` frames while it (1) pans the map, (2) plays the timeline
for 5 s, and (3) drags the slider thumb across the track and back.

| CPU throttle | Pan the map (baseline) | Timeline playback | Slider drag |
| ------------ | ---------------------- | ----------------- | ----------- |
| 1× (run 1)   | 60.2 fps               | 59.9 fps          | 59.7 fps    |
| 1× (run 2)   | 59.6 fps               | 56.2 fps          | 59.6 fps    |
| 4× (run 1)   | 9.1 fps                | 5.9 fps           | 6.4 fps     |
| 4× (run 2)   | –                      | 4.7 fps           | 7.4 fps     |

At 1× every frame takes 16.6–16.7 ms (p50) with no long tasks.

**Why 4× falls short of 60 fps.** On this machine, at 4×, even panning an _empty_ map (no plan)
reaches only about 26 fps. Every frame MapLibre redraws the whole map with WebGL. A DevTools trace
of playback at 4× shows the main thread busy about 2.8 s out of every 3 s. About 2.0 s of that is
spent in `requestAnimationFrame` callbacks, mostly MapLibre's render and the native GL calls it
makes. Style, layout and paint of the page take about 0.35 s. Our own per-frame React work (slider
thumb and label, truck tick) is about 10% of the main-thread time.

**What was fixed along the way**

1. **Per-frame re-tiling.** Changing a data-driven paint property such as the §10.4 blended
   `heatmap-weight` makes MapLibre reload the source on every frame: `receive`, `serialize` and
   `postMessage` were the top functions in the profile. Fix: one heatmap layer per forecast hour,
   cross-faded with `heatmap-opacity`, which only repaints. The worker traffic disappeared from the
   profile.
2. **Slider re-renders.** Playback moves the hour every frame, but the slider shows tenths. Its
   selector now rounds to tenths: about 20 React renders a second instead of 60.
3. **Tested and rejected:** dropping the frosted-glass `backdrop-filter` while the map moves made
   no measurable difference, so the blur stays.

## API timings (local, synthetic scenario weather)

| Request                 | First call (routes and weather already in the provider caches) | Identical repeat               |
| ----------------------- | -------------------------------------------------------------- | ------------------------------ |
| `POST /api/plan`        | 2.8 s (routes decoded, measured and simplified again)          | 24 ms (response cache, 10 min) |
| `GET /api/heatmap/{id}` | 0.66 s                                                         | 15 ms (response cache)         |

Heatmap payload: 26.8 KB of JSON (235 points × 49 hours), sent gzip-compressed.
