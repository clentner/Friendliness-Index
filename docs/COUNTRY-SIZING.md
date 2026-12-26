# Country coverage estimates

[Open the planner](https://maps.chrislentner.com/qa/countries/) or see the
[December 26, 2026 snapshot](country-estimates.csv). The default selection
includes Canada, Mexico, Japan, the whole island of Cyprus and 17 western
European countries. The US is already live. The model estimates additional
compressed score data and file counts. It excludes extracts, temporary files,
compute, boundary metadata, hosting charges and copies for future QA snapshots.

## Regenerate

Use the national build environment (requirements-region.txt plus pyshp 3.2.0)
with curl available. From the repository root, run the following against a
complete US-only site, including its QA library.

    python -m scripts.country_size --site build/refresh/site --output build/refresh/site/qa/countries
    python -m unittest discover -s tests -p test_country_size.py

The command writes index.html and countries.csv. It does not deploy or rescore.
Rerun it after assembling a fresh site directory to include the planner. The
default output outside the site is build/sizing/report. The HTML works offline
with its CSV beside it. Allow about 110 MB of downloads on a cold run, including
a 5 MB boundary file. Cached runs use no network. Use a fresh --cache directory
to pick up a newer BRouter listing or if the server changed during collection.

## Inputs and calculation

- [Natural Earth 1:10m map units](https://www.naturalearthdata.com/downloads/10m-cultural-vectors/10m-admin-0-details/)
  supply planning outlines, grouped by ISO_A2_EH. The outer US islands have
  their own UM row. Cyprus combines all parts of the island. Special units
  without codes use Natural Earth identifiers. This is a geographic grouping,
  independent of OSM relations and extract-provider boundaries.
- [BRouter](https://brouter.de/brouter/) uses data from
  [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) under
  ODbL. The [RD5 directory](https://brouter.de/brouter/segments4/) lists
  1,142 files in this snapshot. Read the byte offsets of each 1/32-degree
  routing cell using HTTP ranges for large files and a single request for
  small ones. Cache just the cell payload lengths. See the BRouter
  [file](https://github.com/abrensch/brouter/blob/master/brouter-mapaccess/src/main/java/btools/mapaccess/PhysicalFile.java)
  and [cell](https://github.com/abrensch/brouter/blob/master/brouter-mapaccess/src/main/java/btools/mapaccess/OsmFile.java)
  indexes. There is no need for worldwide PBFs or a scoring run.
- Assign each routing cell center to its planning boundary and Mercator z9
  pack. For tiny areas without a center, apportion intersecting cells by area.
  The US build gives the probability of a nonempty walking pack in nine
  routing-volume bands. BRouter includes routes the walking filter excludes.
  For each pack the model fits gzip size to the sum of cell kB and the sum
  of square roots of cell kB, scaled by the secant of latitude. It corrects
  mean size per band and applies the observed US overview byte overhead.
- For each combination, combine the probabilities that all children are
  empty by multiplication, assuming independence. Deduplicate z9, z6, z3
  and z0 keys and remove the existing US keys. Estimated bytes are additive
  and ignore compression interactions at borders. A new region can increase
  the size of a shared file even when it adds zero new files.
- The all-routes scenario includes every file with a routing signal.
  The land scenario includes every pack touching the outline, even ice
  sheets. Neither is a strict guarantee. Four areas lack any routing signal
  and contribute only to the land scenario. Boundaries and cell centers
  can miss small features. At latitudes beyond Web Mercator, areas are
  clipped to the representable grid.

## Calibration check

Five geographic folds hold out groups of 8 by 8 detail packs. The aggregate
prediction was 3,201 files and 434.74 MB against 3,222 and 435.40 MB published.
The Alaska subset predicted 837 files and 11.35 MB against 820 and 8.98 MB.
These tests share one country's coverage and mapping practices. They do not
measure international accuracy. Sparse regions and unusually dense OSM
mapping can differ materially. Recheck the actual build before deployment.

The published snapshot counts 7,803 inputs, including the planner, CSV and
_headers. The build rejects 18,000 or more inputs. See the
[Cloudflare Pages limits](https://developers.cloudflare.com/pages/platform/limits/).
