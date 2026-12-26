export const views = {
  oneonta: ['Oneonta, NY', -75.062, 42.457, 13.35, 'Follow Main Street, then check the gaps in the blocks north of downtown.'],
  mateo: ['San Mateo, CA', -122.326, 37.546, 11.15, 'Compare the hills west of town with the streets around the train station.'],
  fremont: ['Fremont & Milpitas, CA', -121.918, 37.486, 11, 'Can you spot the town centers without tracing every trail in the hills?'],
  marin: ['Sausalito & Marin, CA', -122.514, 37.872, 11.3, 'Look across Richardson Bay and along the Marin Headlands.'],
  oakland: ['Oakland & Berkeley, CA', -122.25, 37.837, 10.65, 'Look for downtown Oakland, the Berkeley street grid and the hills to the east.'],
  sf: ['San Francisco, CA', -122.424, 37.777, 11.7, 'Compare the density of the Mission and the Financial District.'],
  sfblocks: ['San Francisco blocks', -122.4145, 37.777, 12.25, 'Check the Tenderloin and Mission blocks, the freeways and the edges of the bay.'],
  mission: ['Mission District, CA', -122.418, 37.76, 13, 'Look between the bright north–south streets, then compare the larger gaps.'],
  tenderloin: ['Tenderloin, CA', -122.4136, 37.7858, 13.7, 'Check the small blue gaps between closely spaced streets.'],
  raleigh: ['Eastern North Carolina', -77.38, 35.39, 6.4, 'Check the quiet ground between Raleigh and the coast.'],
  davis: ['Davis Square, MA', -71.1227, 42.3967, 13, 'The busiest stretch of the square should stay red.'],
  harvard: ['Harvard Square, MA', -71.119, 42.3735, 13, 'Look for a red center and just a few hints of pink.'],
  bos: ['Boston & Cambridge, MA', -71.088, 42.371, 11, 'Check whether the river and the walkable centers are easy to distinguish.'],
  ny: ['Manhattan, NY', -73.991, 40.731, 11, 'Look for separate streets within the magenta core.'],
  texas: ['Central Texas', -96.62, 30.04, 5.35, 'Can you spot compact Austin among the larger metros?'],
  austin: ['Austin, TX', -97.742, 30.268, 11, 'Check the compact downtown north of the river.'],
  houston: ['Houston, TX', -95.365, 29.756, 11, 'Follow the business districts across the wider street grid.'],
  ks: ['Overland Park, KS', -94.69254, 38.99464, 13, 'Check the garden cluster before and after the revised counting rules.'],
  us: ['Lower 48', -96, 38.5, 2.6, 'Compare metro centers with the rural areas between them.']
};
export const pairs = {
  texas: ['Austin · Houston','austin','houston',9.5],
  kc: ['Philadelphia · Kansas City','philly','kc',8],
  squares: ['Davis · Harvard','davis','harvard',13],
  east: ['Boston · Manhattan','bos','ny',11],
  bay: ['San Mateo · Oakland','mateo','oakland',11],
  small: ['Oneonta · Davis','oneonta','davis',13]
};
views.philly = ['Philadelphia, PA', -75.1636,39.9526,10,'Look for a continuous downtown core.'];
views.kc = ['Kansas City, MO', -94.5786,39.0997,10,'Compare the individual neighborhood centers.'];
export const styles = {
  iowa: ['Before wash', 'The original colors at the Iowa checkpoint. Even a zero gets a blue tint.'],
  fade: ['Fade low scores', 'Zero disappears. Blue fades in gradually. Yellow, red and pink stay unchanged.'],
  peaks: ['Hotspots only', 'Hide weak signals and bring the overlay back gradually near teal.'],
  wash: ['Blue wash', 'Low scores fade into a blue background that darkens as you zoom out. Tap for actual block scores.'],
  tiny: ['Small gaps', 'Fill only enclosed gaps up to 4,000 m² and 120 m across. Taps still report missing samples.'],
  blocks: ['Block interiors', 'Fill only enclosed gaps up to 8,000 m² and 165 m across. Taps still report missing samples.'],
  broad: ['Larger blocks', 'Fill only enclosed gaps up to 15,000 m² and 235 m across. Taps still report missing samples.'],
  streets: ['Clearer streets', 'The same fade with stronger street labels and more of the underlying map showing through.'],
  base: ['Map only', 'The underlying street map without walking scores.']
};
export const history = {
  original: ['Original national', 'Dec 25, 2026 · First national release. Older NY and MA grids, maximum-based overviews and a ceiling of 30.'],
  metro: ['After Massachusetts', 'Dec 26, 00:09 ET · Continuous zoom and new colors. New York still uses its older grid.'],
  ny: ['After New York', 'Dec 26, 00:12 ET · New York switches to a 32 m street search radius and updated destinations.'],
  iowa: ['After Iowa', 'Dec 26, 00:44 ET · 27 states and DC rescored. California still uses the original street grid.'],
  live: ['Live scores', 'The latest published score data and palette. This view follows future releases.']
};
