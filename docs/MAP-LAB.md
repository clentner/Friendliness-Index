# Map lab

[Experiments](https://maps.chrislentner.com/qa/) · [City pairs](https://maps.chrislentner.com/qa/?tab=pairs&view=texas) · [Release history](https://maps.chrislentner.com/qa/?tab=history&view=oneonta&a=metro&b=ny)

The comparison library runs separately from the production viewer. Share a
position using **Copy link**. The link stores the tab, preset, both treatments,
center, zoom and layout. There is no account or local-storage dependency.
Pan or zoom either map. City pairs preserve the Web Mercator offset from each
city center. Taps always report the block score, even in a metro view.

## Texture experiment

At z11 and above, the national viewer uses the street grid. In the archived
Iowa viewer, code 0 is
unsampled ground and fully transparent. Code 1 represents a sampled score of
zero after rounding. It gets 128/255 opacity in the tile. Code 2 jumps to
215/255, before multiplying both by the layer opacity of 0.84.

In a 2 km square centered at 42.457, −75.062 in Oneonta, the native street
raster changed from 92.4% sampled to 73.0%. Count horizontal and vertical
neighbor pairs where only one cell was sampled. There were 274 such pairs
before the NY release and 1,426 after it. This compares whole releases,
including changed inputs and a reduction in the street search radius from
75 m to 32 m. The San Mateo and East Bay grids were unchanged in this
comparison.

Fade multiplies alpha by smoothstep from display codes 1 to 91. Blue wash
adds a uniform tint below the same treatment. The tint also covers water and
unsampled areas. Clearer streets tests more basemap contrast and a translucent
street layer on top. Hotspots only moves the opacity transition to 45–114.
These choices change neither scoring nor aggregation. The reference and the
experiments use the same Iowa checkpoint throughout the country.

Blue wash is now the production treatment. The street layer and the
scores surround a blue background layer with opacity 0.62 at zoom 7,
0.46 at zoom 11 and 0.34 at zoom 13. The Scores switch hides both the
wash and the score layers. Compare the Iowa checkpoint and Live scores
in History to see the difference. Later releases also change the scores.

## Block interiors

[San Francisco](https://maps.chrislentner.com/qa/?view=sfblocks&a=wash&b=blocks)
compares Blue wash with an experiment that interpolates the display color
inside small enclosed groups of unsampled street cells. Both panels use the
same archived grid. The experiment leaves actual low scores alone. The
street grid also supplies camera zooms 9 and 10 before downsampling.
At camera zoom 8 and below the national overviews are unchanged.

The worker connects missing cells in eight directions. It rejects components
that reach the edge of a padded window or exceed either a physical area limit
or a maximum east–west or north–south span. The three presets pair 4,000 m²
with 120 m, 8,000 m² with 165 m and 15,000 m² with 235 m. These are limits on
the missing portion of a block. The worker averages the four adjacent values
in the logarithmic display scale until stable, keeping measured samples fixed.
The estimate never enters the source grid or tap results. Small enclosed
patches of water, rail yards and open land can still receive an estimate.

    node --test tests/blocks.test.cjs

## Rebuilding and maintaining the library

Use the current production Pages deployment ID from the project and optional
paths to local site caches. Build into a fresh ignored directory when changing
the root deployment or release list.

    python -m scripts.map_qa --current DEPLOYMENT_ID --output build/library PATH_TO_SITE_CACHE
    node --test tests/qa-colors.test.cjs
    node scripts/map-qa-check.cjs https://maps.chrislentner.com

The builder checks the active manifest, loads versioned worker scripts,
checks score pack hashes and shares identical packs among historical views.
Only the public site and the QA library belong in a Pages deployment.
Keep build logs, data extracts and private screenshots outside it.
The underlying street tiles are current OpenStreetMap tiles for all releases.

For a new checkpoint append its immutable Pages deployment ID to RELEASES
in scripts/map_qa.py and add a label and the change in web/qa/views.js.
Register the key for the manifest in surface.js and the worker in worker.js.
Check the protocol, layer opacity and zoom rules against the archived viewer.
The lab reproduces the older maximum and newer continuous renderers, without
archiving the surrounding site controls. Keep existing aliases stable.
For a new comparison add entries to views or pairs in web/qa/views.js.
When shipping a Map lab change, update the release suffix on the script and
stylesheet in web/qa/index.html. The script passes this key to the view list,
map controller, worker and experimental effects. The QA page and scripts
revalidate on use. Archived packs keep immutable, content-addressed URLs.

For an ongoing refresh copy the assembled qa directory under
build/refresh/site before the next deployment. It is independent of the
root datasets directory that the national scorer prunes. When publishing a
library update, compare the live release ID and root files again immediately
before deployment to avoid replacing another session's work.
