"""Every threshold and default used by the domain, in one place (Spec §5 to §7).

Units are fixed across the domain: miles, mph, inches per hour, seconds, pounds.
"""

from typing import Final

# --- §5.1 Wind bands (mph, sustained wind_speed_10m; D2). Each value is a band's lower edge.
WIND_MODERATE_MPH: Final = 25.0
WIND_HIGH_MPH: Final = 35.0
WIND_SEVERE_MPH: Final = 45.0
WIND_NO_TRAVEL_MPH: Final = 55.0

# --- §5.1 Rain bands (in/hr, rain + showers; D3). Severe includes its upper edge (D1).
RAIN_MODERATE_IN_HR: Final = 0.10
RAIN_HIGH_IN_HR: Final = 0.25
RAIN_SEVERE_IN_HR: Final = 0.50
RAIN_SEVERE_MAX_IN_HR: Final = 1.00

# --- §5.1 Snow bands (in/hr). Severe includes its upper edge (D1).
SNOW_MODERATE_IN_HR: Final = 0.5
SNOW_HIGH_IN_HR: Final = 1.0
SNOW_SEVERE_IN_HR: Final = 2.0
SNOW_SEVERE_MAX_IN_HR: Final = 3.0

# --- §5.2 Load rules (lb, strict ">"): heavier trucks escalate a wind band by one level.
LOAD_NO_TRAVEL_IN_SEVERE_WIND_LB: Final = 30_000
LOAD_SEVERE_IN_HIGH_WIND_LB: Final = 40_000

# --- §6 Ranking: compare at fixed precision so float noise never decides a recommendation.
RANKING_MILES_DECIMALS: Final = 1
AVG_RISK_DECIMALS: Final = 2
RANKING_DURATION_DECIMALS: Final = 0

# --- §7.7 Scoring invariant: per-level miles must sum to the route distance.
MILES_SUM_TOLERANCE: Final = 0.01

# --- §7.1 Geo
MAX_LATITUDE: Final = 90.0
MAX_LONGITUDE: Final = 180.0
EARTH_RADIUS_MI: Final = 3958.7613

# --- §7.3 Checkpoints
CHECKPOINT_INTERVALS_MI: Final = (10, 25, 50)
DEFAULT_CHECKPOINT_INTERVAL_MI: Final = 25
DESTINATION_SNAP_MI: Final = 0.01

# --- §7.6 Alternatives (index cell size is an implementation choice for fast overlap checks)
POLYLINE_INDEX_CELL_DEG: Final = 0.1
REQUESTED_ALTERNATES: Final = 2
MAX_ROUTES: Final = 3
ROUTE_LABELS: Final = ("A", "B", "C")
DEDUP_SAMPLE_STEP_MI: Final = 1.0
DEDUP_NEAR_MI: Final = 0.5
DUPLICATE_OVERLAP_FRACTION: Final = 0.8
VIA_OFFSET_FRACTION_OF_STRAIGHT_LINE: Final = 0.12
VIA_OFFSET_MIN_MI: Final = 15.0
VIA_OFFSET_MAX_MI: Final = 80.0
VIA_POSITIONS: Final = (0.5, 0.33, 0.66)
MAX_DETOUR_DURATION_RATIO: Final = 1.5

# --- §7.8 Heatmap corridor (the route sampling step is an implementation choice)
CORRIDOR_SAMPLE_STEP_MI: Final = 5.0
CORRIDOR_BUFFER_MI: Final = 40.0
CORRIDOR_SIMPLIFY_TOLERANCE_MI: Final = 0.5
CORRIDOR_MAX_POINTS: Final = 1_200
CORRIDOR_GRID_START_DEG: Final = 0.15
CORRIDOR_GRID_STEP_DEG: Final = 0.05
CORRIDOR_GRID_MAX_DEG: Final = 0.5

# --- §7.9 Weather cache key rounding
COORD_CACHE_DECIMALS: Final = 1

# --- D11 Heatmap time axis
HEATMAP_HOURS: Final = 48
