const mode = new URL(self.location.href).searchParams.get('mode');
if (mode === 'original' || mode === 'metro' || mode === 'ny') {
  importScripts(mode + '.js');
} else {
  importScripts('iowa.js');
  if (['fade','peaks','wash','streets','tiny','blocks','broad'].includes(mode)) {
    importScripts('effects.js');
    restyle(palettes, intensity, mode);
  }
  if (['tiny','blocks','broad'].includes(mode)) {
    importScripts('blocks.js');
    enableBlocks(mode);
  }
}
