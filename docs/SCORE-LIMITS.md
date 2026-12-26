# Choosing a walking score display limit

Use **100 for display** and retain uncapped values for analysis and taps.
The comparison holds colors fixed through 30. Above 30 it moves along
the red, magenta and light pink gradient by the fraction
`log((score + 1) / 31) / log((limit + 1) / 31)`, clamped to 1.
With the chosen limit, red deepens through 40 and reaches magenta at 50.
In the 10 km samples below, that leaves 1,560 scores above 50 in New York,
284 in San Francisco and three in Boston.
Changing the denominator for the entire 0–30 scale would also change
the colors of ordinary streets and the inputs to the overview algorithm.

## Six downtown samples

Counts are raw grid scores strictly greater than the column heading.
P90, P95 and P99 describe only scores above 30. The combined row pools
samples, so New York has a large influence. No city boundaries or population
weights enter the statistics.

| Downtown | Scored | >30 | >50 | >75 | >100 | >150 | P90 | P95 | P99 | Peak |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| New York | 85,285 | 8,331 | 1,560 | 191 | 8 | 0 | 58.2 | 66.5 | 82.9 | 106.3 |
| Chicago | 68,277 | 82 | 0 | 0 | 0 | 0 | 34.3 | 35.1 | 36.3 | 37.3 |
| San Francisco | 53,001 | 1,510 | 284 | 58 | 1 | 0 | 60.9 | 71.8 | 88.4 | 104.2 |
| Boston | 84,687 | 307 | 3 | 0 | 0 | 0 | 44.2 | 45.9 | 49.6 | 54.2 |
| Seattle | 91,843 | 799 | 69 | 0 | 0 | 0 | 48.7 | 57.9 | 69.8 | 74.4 |
| Philadelphia | 88,057 | 103 | 0 | 0 | 0 | 0 | 37.9 | 39.6 | 42.5 | 43.1 |
| **Combined** | **471,150** | **11,132** | **1,916** | **249** | **9** | **0** | **57.3** | **66.4** | **82.9** | **106.3** |

The 100 limit clips 0.081% of the samples above 30. At 150, even the
highest sample reaches only 78% of the extra color range. The two highest
samples by city were near (40.71799, −73.99721) in New York and
(37.79608, −122.40675) in San Francisco. These windows cannot establish
a nationwide maximum. Check the full-run distribution again before release.

## Method

Each city uses a 10 km square rounded to the nearest whole number of
national grid cells. The script records the centers in `CITIES`. It reads
the 2026-12-24 Geofabrik state extracts, using the destination policy from
`codex/garden-sites` at `cb73fb3`. The study includes the New Jersey side
of the New York and Philadelphia squares. State coverage masks and routing
are separate. Cross-border walks can be undercounted.

The source crop adds 3 km per side for context. Each scoring pass keeps
55 extra grid cells around the square, enough for the 800 m walk and
connectors. All six samples use the same [national metric](CONTIGUOUS.md)
including the 32 m query and 35 m destination snaps. This replaces the
older regional method for this experiment in New York and Massachusetts.
The study saves float32 grids before byte encoding. The comparison shows
block data at different magnifications without the metro overview filters.
It leaves the national data, production scoring and deployed map unchanged.

## Reproduce

From the project root use the national Python dependencies, Census state
boundaries in `data/states.zip`, the compiled `build/routes.dll` and Node.
Supply the dated PBFs for NY, MA, IL, WA, CA, PA and NJ in the data directory.
A matching legacy road cache can save extraction time. Destinations are
always re-extracted. Keep the policy and road sources fixed through a run.

```powershell
git archive -o build/policy.zip cb73fb3 pilot/sites.py poi_config.json
Expand-Archive build/policy.zip -DestinationPath build/cap-policy
python -m scripts.cap_study --data data --policy build/cap-policy IL WA PA NJ CA NY MA
python -m scripts.cap_study --data data --score NY IL CA MA WA PA
python -m scripts.cap_study --report
```

Open `build/caps/index.html` in a modern browser. The file embeds all six
uncapped grids and works offline. The summary is in `build/caps/results.csv`.
The inputs come from [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)
via Geofabrik.
