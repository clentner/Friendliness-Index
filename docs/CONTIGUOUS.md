# Contiguous US walking access

[Production map](https://maps.chrislentner.com/) · [Live coverage manifest](https://maps.chrislentner.com/manifest.json)

The release order uses WGS84 distances between the centroids of 2023 Census
cartographic state geometries and Massachusetts. MA and NY were already live.
DC is included. The first additions are RI, CT, NH, VT, NJ, ME, DE, PA and MD.
Each addition has its own production deployment. A failed preflight, deployment
or live smoke test stops the queue.

## Metric and limitations

The fixed walking score sums exp(-distance/120) for destinations reached
within 800 m, including both connectors. The network is undirected. OSM node
IDs determine connections, so roads that cross at different levels do not
connect unless they share a node. Motorways and motorway links are excluded.
A query cannot reach a disconnected destination just because it is close.

The original MA/NY grids are sampled at Web Mercator pixel centers. New states
use the same destination rules in poi_config.json on accessible nodes and ways,
with a way represented by its mean vertex position. Relation-only destinations
are omitted. The graph is subdivided at most every 20 m. A destination snaps
within 35 m, and a pixel center within 32 m. These short connectors approximate
entrances and can still snap to the wrong side of a barrier. The older grids
used 75 m snaps. Each new state uses its own Geofabrik extract, so destinations
across state lines can be undercounted. The 55-pixel graph buffer covers walks
across internal block boundaries. Ground scale uses the latitude at the block
center. New scores and old scores are comparable estimates with differences
in sampling, source coverage and snapping.

The original engine already ran Dijkstra from destinations. The native kernel
reuses scratch storage and walks the list of queries attached to settled
vertices. It performs one search per snapped destination, including multiple
destinations at the same vertex. A synthetic regression checks disconnected
sidewalks, a reachable footbridge and an excessive detour against the old scorer.

## City cores and street scores

At country scale each dot compares the same amount of ground. Tap it for
the percentage of a roughly 2 km × 2 km square with walking scores of at
least 5. **Explore blocks** opens that spot at map zoom 13. The street layer
fades in from zoom 6 to 8, with the dots fading out from 7 to 8. At zoom 8
the legend and taps switch to street scores. The street raster still shows
the peak in each pixel and taps still use the full detail grid.

`scripts/city_cores.py` reads the merged z12 samples across all pack boundaries.
It centers a square on each sample scoring 5+ (byte 134 or above), correcting
the pixel width for latitude. The threshold is a display choice, roughly five
destinations at zero walking distance or more at longer distances. Each
qualifying cell contributes equally, even at the 30+ ceiling. The denominator
includes water, disconnected land and missing data. This can depress results
near coasts, incomplete mapping and coverage edges. The dots describe local
concentration. They make no claim about municipal averages, population served
or connectivity between all qualifying cells.

The builder keeps the strongest center first, suppresses others within 4 km
of each retained center, and omits shares below 1%. The compact JSON rows
hold longitude, latitude, percent and first display zoom. Nearby dots appear
as screen space opens up. The two widest zooms use the same set. Colors run
from 0% to 80%+, with exact estimates rounded to one decimal in the popup.
Zooming never changes a dot's share or combines it with a neighbor.

### Checks against the 39 states plus DC snapshot through Wyoming

For the original raster, count pixels with centers within 10 km of
(-75.1636, 39.9526) and (-94.5786, 39.0997), using local Mercator ground
scale. The table uses **tile** zoom, with 256 px tiles, and counts the
orange-to-red end of the palette (byte 213+, score about 16.57+).

| Comparison | Philadelphia | Kansas City |
| --- | ---: | ---: |
| Original z6 | 7/91 (7.69%) | 7/86 (8.14%) |
| Original z9 | 54/5,712 (0.95%) | 13/5,580 (0.23%) |
| Original z12 | 1,158/365,995 (0.316%) | 145/357,118 (0.041%) |
| Strongest core, share scoring 5+ | 66.3% | 33.2% |

In North Carolina east of 78.64° W, 17 of 59 original z2 pixel centers
inside the state were yellow or warmer (byte 171+). The highest core share
there was 5.4%. The overview now uses a muted coverage fill and separate
markers. It makes no requests for the peak raster below map zoom 6.

To refresh an existing local `build/us` after the setup below, run
`python -m scripts.national --refresh-viewer`. This rebuilds the dot file
from the manifest's merged score packs, updates the viewer and runs the
site size checks locally. It skips scoring and deployment. Normal state
staging refreshes the same file automatically.

## Storage

One byte per z12 pixel (roughly 25–35 m). Zero means no data. Values 1–255
encode rounded log1p scores from 0 through 30, with saturation shown as 30+.
Taps decode this same grid. A z9 file contains 2048 × 2048 pixels, gzip encoded.
Each level above it stores maxima over 8 × 8 neighborhoods. A worker renders
the intermediate zooms, retains six decoded grids and runs two fetches at once.
Neighboring states share files. Source files, exact floats and graph caches
stay off the site. Previous R2 objects are retained for rollback.

The build rejects 18,000 or more inputs or an asset at least 22 MiB before
upload, allowing headroom under [Pages Free limits](https://developers.cloudflare.com/pages/platform/limits/).
The deployed files use Pages only. Prior R2 usage and other projects remain
separate. Local disk processing stops below 25 GiB free before the next state.

## Reproduce on Windows

Use Python 3.13, requirements-region.txt and pyshp 3.2.0, Node with npm ci,
Chrome and Zig 0.14.1. Set PYTHONPATH to include the repo.
Download the [Census boundaries](https://www2.census.gov/geo/tiger/GENZ2023/shp/cb_2023_us_state_500k.zip)
to data/states.zip. Set FI_PREVIOUS to the old build root containing
build/ma-run/scores.f32, build/ny-run/scores.f32, build/ma-ny-continuous-ui300
and data/ma-20261001. Remaining extracts use Geofabrik's 2026-12-24 snapshot
and published checksums. Dated extracts may expire upstream.

    zig cc -O3 -shared scripts/walk.c -o build/routes.dll
    python -m unittest discover -s tests
    python -u scripts/national.py

With FI_WRANGLER unset the script stops after local QA of the next state.
Setting it to the signed-in Wrangler CLI path enables production. Preserve
data, build/us and build/releases.jsonl together on restart. After an interruption
during deployment, compare the live manifest to the staged manifest and verify
the live release before advancing the receipt. The public manifest is the
authority for present coverage. The pre-expansion deployment is
[available here](https://b60a08f4.friendliness-index.pages.dev).

