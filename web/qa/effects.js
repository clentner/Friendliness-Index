// Only alter how a sample is painted. Never change its coverage or tap value.
function strength(v, from, to) {
  const t = Math.max(0, Math.min(1, (v - from) / (to - from)));
  return t * t * (3 - 2 * t);
}

function restyle(palettes, intensity, style) {
  for (let z = 2; z <= 12; z++) {
    const bytes = new Uint8ClampedArray(palettes[z].buffer);
    for (let raw = 1; raw <= 255; raw++) {
      const v = intensity(raw, z);
      const opacity = style === 'peaks' ? strength(v, 45, 114) : strength(v, 1, 91);
      bytes[4 * raw + 3] *= opacity;
    }
  }
}
