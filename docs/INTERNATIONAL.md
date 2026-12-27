# International release

The release pipeline adds countries and territories to the verified US site in a separate
build directory. The US default camera and URL format stay the same. Area
codes go under `countries` in the manifest, independently of `states` (CA can
mean both California and Canada). An area record contains its name, bounds,
and the Geofabrik snapshot date. A record in the local release ledger means
the production manifest and live browser tests passed.

## Puerto Rico

Puerto Rico follows the initial 22 additions. It uses the same December 24
Geofabrik snapshot and scoring policy, with a dedicated US Puerto Rico extract
and the Census cartographic boundary from data/states.zip. The finer shoreline
keeps streets in Old San Juan and Culebra. The PR entry in the manifest's
`countries` collection leaves the state release ledger and Home view unchanged.

Street and overview checks cover [Old San Juan](https://maps.chrislentner.com/#14/18.4655/-66.116),
[Ponce](https://maps.chrislentner.com/#13/18.011/-66.614),
[Mayagüez](https://maps.chrislentner.com/#13/18.20/-67.14),
[Vieques](https://maps.chrislentner.com/#13/18.148/-65.443) and
[Culebra](https://maps.chrislentner.com/#13/18.302/-65.302).

## Initial release of December 27, 2026

[Production map](https://maps.chrislentner.com/) · [Release snapshot](https://19dd9cb0.friendliness-index.pages.dev/)

All 22 additions passed 37 live street and overview checks on the final
deployment. The 50 states and DC also passed their sample checks. Comparing
the original 3,222 US detail grids found 147 changed packs and no lower
values in the byte grids or stored high scores.

The combined release adds 4,821 files and 762,046,097 bytes of compressed
score data. It contains 8,158 score files and 12,623 public files overall.
Including the headers file, 12,624 inputs leave room for 5,375 more under
the current build guard. The coverage planner estimates use the earlier
US-only release as their reference.

Each link opens the center of a checked street cell. The file column counts
new score files at publication time, after reusing files shared with earlier
releases. Italy, San Marino and Vatican City were published together.

| Coverage | Checked locations | New files |
|---|---|---:|
| Cyprus (whole island) | [Nicosia south](https://maps.chrislentner.com/#13/35.171704/33.359127) · [Nicosia north](https://maps.chrislentner.com/#13/35.177597/33.361187) · [Limassol](https://maps.chrislentner.com/#13/34.676559/33.042927) | 12 |
| Andorra | [Andorra la Vella](https://maps.chrislentner.com/#13/42.508426/1.534138) | 4 |
| Monaco | [Monaco](https://maps.chrislentner.com/#13/43.739724/7.426243) | 2 |
| Liechtenstein | [Vaduz](https://maps.chrislentner.com/#13/47.139643/9.522572) | 2 |
| Luxembourg | [Luxembourg City](https://maps.chrislentner.com/#13/49.614380/6.127453) | 5 |
| Turkey | [Istanbul](https://maps.chrislentner.com/#13/41.019930/28.962536) · [Ankara](https://maps.chrislentner.com/#13/39.922244/32.856159) | 275 |
| Mexico | [Mexico City](https://maps.chrislentner.com/#13/19.433410/-99.142857) · [Guadalajara](https://maps.chrislentner.com/#13/20.689483/-103.353710) | 476 |
| Portugal | [Lisbon](https://maps.chrislentner.com/#13/38.720742/-9.154186) · [Funchal](https://maps.chrislentner.com/#13/32.651661/-16.909161) · [Ponta Delgada](https://maps.chrislentner.com/#13/37.748051/-25.675220) | 66 |
| Ireland | [Dublin](https://maps.chrislentner.com/#13/53.353728/-6.258945) | 59 |
| Switzerland | [Zürich](https://maps.chrislentner.com/#13/47.382660/8.528996) | 26 |
| Belgium | [Brussels](https://maps.chrislentner.com/#13/50.855484/4.355564) | 25 |
| Austria | [Vienna](https://maps.chrislentner.com/#13/48.217696/16.377010) | 52 |
| Netherlands | [Amsterdam](https://maps.chrislentner.com/#13/52.381782/4.885654) | 26 |
| Spain | [Madrid](https://maps.chrislentner.com/#13/40.428002/-3.710461) · [Las Palmas](https://maps.chrislentner.com/#13/28.132701/-15.440426) | 189 |
| Italy, San Marino, Vatican | [Rome](https://maps.chrislentner.com/#13/41.907771/12.477207) · [San Marino](https://maps.chrislentner.com/#13/43.936844/12.446651) · [Vatican City](https://maps.chrislentner.com/#13/41.903171/12.452831) | 152 |
| United Kingdom | [London](https://maps.chrislentner.com/#13/51.516968/-0.142307) · [Belfast](https://maps.chrislentner.com/#13/54.602798/-5.927296) · [Edinburgh](https://maps.chrislentner.com/#13/55.958138/-3.189983) | 198 |
| Japan | [Tokyo](https://maps.chrislentner.com/#13/35.701777/139.695454) · [Osaka](https://maps.chrislentner.com/#13/34.681923/135.501423) | 234 |
| Germany | [Berlin](https://maps.chrislentner.com/#13/52.528859/13.394566) · [Munich](https://maps.chrislentner.com/#13/48.145129/11.560535) | 161 |
| France | [Paris](https://maps.chrislentner.com/#13/48.869570/2.335453) · [Marseille](https://maps.chrislentner.com/#13/43.300821/5.376263) | 197 |
| Canada | [Toronto](https://maps.chrislentner.com/#13/43.662532/-79.384289) · [Vancouver](https://maps.chrislentner.com/#13/49.290986/-123.134251) · [Montréal](https://maps.chrislentner.com/#13/45.510317/-73.563595) · [Iqaluit](https://maps.chrislentner.com/#13/63.744163/-68.511257) | 2,660 |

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
