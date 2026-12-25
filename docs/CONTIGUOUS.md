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

### Counting recreation sites

A single playground, miniature golf course or public swimming facility contributes
one POI even when mapped in pieces. Independent rides, animal exhibits, shops,
food stands and market stalls remain individual destinations. There is no general
limit on the number of destinations inside a park, mall or other property.

For leisure=swimming_pool and leisure=sports_centre with sport=swimming,
require evidence of public use. Accept public or permissive access, a public
operator, an admission fee, or a named swimming centre with opening hours.
Explicit private, resident-only and personal pool tags take precedence.
A name or access=customers alone is insufficient. This can omit public pools
whose OSM records lack access or operating details.

Group within each category before snapping. Fully contained features belong
to their enclosing site. Allow for inaccurate outlines when an unnamed part
is at least 80% inside a boundary at least ten times its area and its
representative point lies inside. For remaining pieces use short links between
representative points, shortest first. The site_spacing_m settings are 20 m
for mini golf, 30 m for playgrounds and 35 m for swimming. Distinct names
block proximity merging, and the bounding box diagonal of a group in
Earth-centered coordinates cannot exceed 150 m. Use a named point when
available, breaking ties by distance to the group center. The spacing rule
can join adjacent unnamed venues or split widely separated pieces.

### Garden sites

The garden policy in poi_config.json admits named gardens and named allotment
sites. Unnamed botanical gardens, arboreta and community gardens also qualify.
Private or inaccessible gardens, individual allotment plots and excluded
garden types such as residential gardens and landscaping are skipped.
Independent destinations such as cafes remain eligible inside a site.

Before snapping, the importer keeps one representative point per outer garden
site. A qualifying boundary absorbs fully covered garden sections and points.
Adjacent or partially overlapping gardens remain separate. There is no size
cutoff or entrance inference. An absent parent boundary can leave multiple
sections. The national node/way importer still omits relation-only sites.
The MA/NY regional importer also assembles site relation boundaries from
direct member ways. The Overpass pilot only has centers for relations.

For example, OSM way 29078392 in Boston absorbs community garden sections
814025980 through 814025984. The resulting site still needs a walk graph
connection within the normal snap radius.

This policy requires a fresh build. Reindex and rescore MA and NY before
using their grids. Use fresh state output directories, site packs and release
history. Old packs merge by maximum, so overlaying a corrected grid would
preserve inflated scores. Keep the previous deployment separate during QA.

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

