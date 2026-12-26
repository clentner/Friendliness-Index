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

The national scorer now runs directly on all states, including MA and NY.
It uses the same destination rules in poi_config.json on accessible nodes and ways,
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

This policy requires a fresh build. Use fresh state output directories, site packs and release
history. Old packs merge by maximum, so overlaying a corrected grid would
preserve inflated scores. Keep the previous deployment separate during QA.

## Continuous zoom

Every level draws the same walking-access surface. Camera zoom 1 corresponds
to 256 px tile zoom 2. Two neighboring resolutions blend as the camera moves.
Tapping an overview reports an approximate 0–100 position on the color ramp
for that zoom. Compare places at the same zoom. From camera zoom 11 onward,
taps report the walking score, including values above the display limit.

| Camera zoom | What contributes to the color |
| --- | --- |
| 1–5 | Strongest 2 km square, with extra weight for its 500 m center |
| 6 | Strongest 1 km square, with half the extra weight for its 500 m center |
| 7 | Strongest 500 m square average |
| 8–10 | Mean of 8 × 8, 4 × 4 and 2 × 2 block samples respectively |
| 11+ | Original block sample |

`scripts/overview.py` averages the encoded log scores so a handful of extreme
scores have limited influence. Missing ground contributes zero and entirely
unsampled pixels stay transparent. Overlapping squares are centered on z9
samples with positive access. Their widths account for latitude. Fractional
edge cells contribute in proportion to their area. Neighboring packs supply
a margin across edges and corners, including state lines.

Before selecting the strongest square, compare averages at the same center.
Let c be the 500 m average and b the wider average, both normalized to 0–1.
The weight w = b × clamp(3 × (c − 0.5), 0, 1) rises from the palette midpoint
to the orange stop. Add w × max(0, c − b) to b for the 2 km view and half
that amount for 1 km. This preserves a concentration of warm blocks while
limiting the influence of isolated streets. A stronger neighborhood elsewhere
in the pixel cannot supply the center of a different square.

At camera zooms 1–7, a second signal preserves the local street pattern.
The strongest block in a pixel contributes one third of its log intensity.
On its own this reaches at most 56/100 after display contrast. At tile z6
the strongest 2 km core in the surrounding 3 × 3 cells can raise that
fraction. A neighboring core only brings out detail where the pixel has
strong blocks of its own. The viewer uses the larger of this contribution
and the adjusted area value. Coarser levels take the strongest such value
inside each pixel, so separate towns cannot add together.

At camera zooms 4–8 the map gives compact centers a slightly larger
footprint. Each pass looks one pixel in all directions. A neighbor's
influence rises from zero at yellow to full at orange. The receiving
pixel's own strength limits the effect, rising from zero at 18/100 to
full at 47/100 on the initial contrast scale. Each pass moves the pixel
toward a value 2.5 points below the neighboring peak, only if warmer.
Gaps and weak pixels block the effect. Camera zoom 4 gets one pass, 5
gets two, and 6–8 get three. Each level starts from its own unmodified
data so the extra width never accumulates in the country view. Treat
colored area at these scales as a visual cue for nearby access.

Dense centers already stand out. To keep their gaps visible, average
the original yellow-to-orange weights over a 9 × 9 pixel square. The
extra width stays at full strength through 12% mean warmth, tapers
linearly to zero at 30%, and stays off above that. The extra width can
raise a pixel only as far as code 229. It preserves higher values in place.

Nearest-neighbor sampling keeps edges sharp within each level. The viewer
still blends adjacent levels across fractional zooms. Water and
incomplete mapping can depress area averages. The result describes local
concentration without weighting by city boundaries or population.

For contrast, the viewer maps normalized log intensity x to x + g·x·(1−x).
The gain g is 1 at camera zooms 1–5, 2/3 at 6, 1/3 at 7 and zero from 8 on.
Within the yellow-to-red portion of the ramp the viewer applies the same
curve a second time, using the position within that interval as x. The
second gain is 0.9 at camera zooms 5–8, 0.45 at 4 and 9, and zero elsewhere.
These curves preserve ordering and never depend on the visible cities.
Overview taps include both the footprint adjustment and the contrast curves.

The palette uses the value **before display contrast** to distinguish
exceptional areas that would otherwise look equally red. At camera zooms
1–8, the overview codes above 229 deepen to crimson at 245 and reach
magenta at 255. Two shades can share a rounded tap value.

At street level, code 234 begins the transition to vivid red at score 30.
Red deepens to crimson at 40, reaches magenta at 50 and lightens to pale
pink at the [display limit of 100](SCORE-LIMITS.md). The same scale applies
everywhere. In the MA, NY, TX and KS preview, the highest score within
500 m of Davis Square was 31.9 and Harvard Square reached 47.6. Within
500 m of the Lower Manhattan peak, 644 samples exceeded 50. Camera zooms
9 and 10 use this palette on averages of the extended log scores.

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
| New metro peak, tile z6 (0–100) | 97 | 64 |
| New neighborhood peak, tile z7 (0–100) | 95 | 75 |
| New neighborhood peak, tile z8 (0–100) | 96 | 79 |

The same 10 km check around Austin (−97.74, 30.27) and Houston (−95.37,
29.76) found 327 and 12 orange-to-red block samples respectively. The
comparison uses peak color intensity on the 0–100 ramp at each level.

| Comparison | Austin | Houston |
| --- | ---: | ---: |
| Unadjusted 2 km peak, tile z6 | 70 | 58 |
| Adjusted 2 km peak, tile z6 | 92 | 61 |
| Adjusted 1 km peak, tile z7 | 93 | 66 |
| Adjusted 500 m peak, tile z8 | 93 | 67 |

Peak intensity alone misses how visible a small center is. In offline
Chrome at 440 × 346 CSS pixels and device scale 1, count pixels in the
central 64 × 64 square whose red channel exceeds green by at least 40.
Use the map with controls hidden, centered on Austin (−97.742, 30.268)
or Houston (−95.37, 29.755). This measures apparent warmth on screen.
Counts can vary with pixel alignment and fractional zoom.

| Camera zoom | Austin before emphasis (928f918) | Austin now | Houston before and now |
| --- | ---: | ---: | ---: |
| 5.35 | 1 | 10 | 0 |
| 6 | 4 | 23 | 0 |
| 8 | 7 | 37 | 0 |
| 9 | 36 | 47 | 1 |

For a dense center, sample the 86 × 86 pixels around (−73.975, 40.738)
at camera zoom 8, about 20 km on each side. Reducing the extra width in
already warm areas lowered the count at or above 95/100 before rounding
from 1,103 (6d73f1e) to 441. Of those, 354 exceed code 229
and 69 reach the ceiling. Across the full snapshot at camera zoom
6, all 13 pixels at code 242 or higher were within 20 km of that center.

In North Carolina east of 78.64° W, 17 of 59 original z2 pixel centers
inside the state were yellow or warmer (byte 171+). The new surface had
zero such pixels at tile zooms 2 through 7. At tile zoom 8, one of 217,734
pixels reached yellow.

To refresh an existing local `build/us` after the setup below, run
`python -m scripts.national --refresh-viewer`. This rebuilds the overviews
from the manifest's merged score packs, updates the viewer and runs the
site size checks locally. It skips scoring and deployment. Normal state
staging rebuilds the overviews automatically.

## Local state previews

After installing the dependencies below, run this from the repository root.
The preview command does not run the deployment loop. It scores every state
listed and builds one set of overviews in `build/states`.

    python -m scripts.national --preview MA NY TX KS
    python -m http.server 8567 --bind 127.0.0.1 --directory build

Open `/states/` on that local server. Add `--compare-with PATH` to the preview
command to rebuild the same coverage from a previous data directory containing
state subdirectories of scored `.gz` files. Open `/state-compare.html` for
the linked maps. Its presets target these four states. The baseline uses
the same overview algorithm, so the comparison isolates the inputs and
street-level display. For MA and NY the inputs include new street snapping
and updated source dates as well as the changed destination rules.

Use `--workers 1` to limit scoring memory. The default preview uses two
threads and a shared spatial index per state. `--reuse-roads PATH` can copy
unchanged highway segments from a completed cache in another data directory
when both directories reference the same PBF file (including hard links).
Use that option only for matching graph rules. Destinations are re-extracted.
Clear space for a separate state build when changing the source or policy.

## Storage

One byte per z12 pixel (roughly 25–35 m). Zero means no data. Values 1–255
encode rounded log1p scores from 0 through 30. Each z9 pack contains
2048 × 2048 detail pixels, gzip encoded. When a pixel reaches code 255,
the pack appends `FI01` followed by one little-endian uint32 flat index
and float32 score per such pixel. Merges keep the higher score even if
both inputs reached code 255. Older packs with no extension remain readable.
The worker
averages its intermediate levels. Each z6, z3 or z0 pack contains three
separately computed planes, 2048², 1024² and 512² bytes, in that order.
The manifest marks this layout as `area-v1`. The worker retains six decoded
packs and runs two fetches at once.
Neighboring states share files. Source files, full float grids and graph caches
stay off the site. Previous R2 objects are retained for rollback.

The build rejects 18,000 or more inputs or an asset at least 22 MiB before
upload, allowing headroom under [Pages Free limits](https://developers.cloudflare.com/pages/platform/limits/).
The deployed files use Pages only. Prior R2 usage and other projects remain
separate. Local disk processing stops below 25 GiB free before the next state.

## Reproduce on Windows

Use Python 3.13, requirements-region.txt and pyshp 3.2.0, Node with npm ci,
Chrome and Zig 0.14.1. Set PYTHONPATH to include the repo.
Download the [Census boundaries](https://www2.census.gov/geo/tiger/GENZ2023/shp/cb_2023_us_state_500k.zip)
to data/states.zip. Extracts use Geofabrik's 2026-12-24 snapshot
and published checksums. Dated extracts may expire upstream.

    zig cc -O3 -shared scripts/walk.c -o build/routes.dll
    python -m unittest discover -s tests
    python -u -m scripts.national

With FI_WRANGLER unset the script stops after local QA of the next state.
Setting it to the signed-in Wrangler CLI path enables production. Preserve
data, build/us and build/releases.jsonl together on restart. After an interruption
during deployment, compare the live manifest to the staged manifest and verify
the live release before advancing the receipt. The public manifest is the
authority for present coverage. The pre-expansion deployment is
[available here](https://b60a08f4.friendliness-index.pages.dev).


## Replacing a complete national release

For a refresh, keep the last full worktree with its `data/STATE/*.gz` and
`build/us` intact. Use a separate worktree for the new scores. The previous
deployment stays available while each new state replaces its contribution,
including in shared packs. The first release switches all overview levels
and the viewer together. The live manifest lists updated codes in
`refreshed`. Older samples that were capped still display 30+ on tap.

    python -u -m scripts.refresh PATH_TO_PREVIOUS_WORKTREE
    python -u -m scripts.refresh PATH_TO_PREVIOUS_WORKTREE --deploy

The first command only tests the next state locally. The second requires
`FI_WRANGLER` and runs through all 50 states plus DC. Set `PYTHONPATH` to the
repository root. Reuse a highway cache only with identical graph rules and
the same source file. Destinations and scores use the new POI policy.
Completed preview states with matching version stamps can be reused.

Keep `data` and `build/refresh` in place. Repeat the deployment command
after an interruption. Each verified release has a separate atomic
`build/refresh/STATE.json` receipt containing the full published manifest.
On restart the process rebuilds the next release from the original baseline
and completed state grids. It checks production against the prior and
intended manifests, skips the upload if already live, and runs live browser
checks before recording success. An unexpected live manifest stops the run.
After the last receipt the phone-sized regression checks all 51 scores.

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
