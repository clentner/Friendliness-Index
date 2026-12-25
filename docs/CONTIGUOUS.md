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


## Completed rollout

All 48 contiguous states and DC are available in the [final deployment](https://fa069139.friendliness-index.pages.dev).
The [release log](../deploy/contiguous-releases.jsonl) records each new jurisdiction
after live verification. The final site has 2,457 build inputs including _headers,
456,243,535 bytes total, and a maximum asset size of 1,669,967 bytes.
No new R2 objects were uploaded.

For the final phone-sized browser regression, run the following in PowerShell
with the completed data directory. It compares a sample below saturation for
every jurisdiction with the live decoder and loads the normal basemap at 320 px.
This checks delivery and decoding, not independent correctness of the routes.

    python scripts/national-fixtures.py > build/fixtures.json
    node scripts/national-final.cjs

## Alaska and Hawaii

[Alaska](https://7dc7ea37.friendliness-index.pages.dev) and then
[Hawaii](https://e42352b2.friendliness-index.pages.dev) extended the existing
release using the scorer from 95f91ab and the same December 24 Geofabrik
snapshot. The 2,383 original detail file hashes were unchanged. Home retains
the Lower 48 view. The state picker frames Alaska across the date line and
Hawaii around the main islands. Tap longitude wraps at 180 degrees.

The 50 states plus DC use 3,348 build inputs and 467,361,282 bytes. The
largest asset is 1,669,967 bytes. The final browser check matched a score
in all 51 jurisdictions and exercised both island views and Home.
