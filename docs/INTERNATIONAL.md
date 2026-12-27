# International release

The release pipeline adds countries to the verified US site in a separate
build directory. The US default camera and URL format stay the same. Country
codes go under `countries` in the manifest, independently of `states` (CA can
mean both California and Canada). A country record contains its name, bounds,
and the Geofabrik snapshot date. A record in the local release ledger means
the production manifest and live browser tests passed.

## Running and resuming

Use the existing Windows scoring worktree with the dependencies for the US
build, compiled `build/routes.dll`, Chrome, Playwright, the US state shapes
and `build/refresh/site` at deployment 4c586f64. The initial deployment guard
is specific to this rollout. The site contains the QA library and planner.
See [the national process](CONTIGUOUS.md) for the underlying scorer.

1. Set FI_PYTHON to the Python executable in the scoring environment and
   FI_WRANGLER to the authenticated wrangler.cmd. The defaults are python and
   wrangler.cmd on PATH.
2. Run `./scripts/Resume-International.ps1`. This publishes one verified group
   at a time. The same command resumes the first incomplete group. For a
   local check only, run `python -m scripts.international`.
3. The optional `python -u -m scripts.country_sources` can run in a second
   process. It downloads ahead sequentially, checks each published MD5,
   and makes only complete files available to the scorer. File locks
   coordinate the downloader and the rollout. Keep the machine awake and online.
4. To hold at a checkpoint, create the empty file `build/world/pause`.
   Remove it before resuming. The optional download process runs independently.
   An interrupted extraction restarts that region. Scored detail packs,
   completed downloads, and verified releases are reused.

Source extracts and working grids are under `data/international`. Keep
`build/world` intact for recovery. It contains the site, predecessor packs,
country logs, pending manifests and verified receipts. If production changes
independently, the job stops before the next upload. Compare the changes
and reconcile the site before restarting. A completed upload without a
receipt gets checked on the live domain before advancing.

## Scope and checks

The 22 requested countries use [Geofabrik's December 24, 2026 OSM
extracts](https://download.geofabrik.de/) and the same Natural Earth map
units as the [coverage planner](COUNTRY-SIZING.md). Spain uses a second
Canary Islands extract. Portugal covers Madeira and the Azores. The Italian
extract contains San Marino and Vatican City. Those three are one atomic
release with separate score checks. Ireland is clipped independently of the
UK. Cyprus covers the whole island. Named overseas territories with separate
codes are outside the planner selection.

The checks exercise dense street samples and intermediate scores at the
coordinates in scripts/international.py. The street values are compared
with locally decoded packs, including scores above 30. Shared border cells
keep the greater measured value. Each extract has its own walking graph.
Edges near borders or generalized shorelines can have missing or truncated
coverage. The country planner CSV is the pre-expansion US baseline.
