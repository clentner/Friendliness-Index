const settings = new URL(self.location.href).searchParams;
const mode = settings.get('mode');
const revision = '?v='+encodeURIComponent(settings.get('v') || '');
if (mode === 'original' || mode === 'metro' || mode === 'ny') {
  importScripts(mode + '.js');
} else {
  importScripts('iowa.js');
  if (['fade','peaks','wash','streets','tiny','blocks','broad'].includes(mode)) {
    importScripts('effects.js'+revision);
    restyle(palettes, intensity, mode);
  }
  if (['tiny','blocks','broad'].includes(mode)) {
    importScripts('/blocks.js'+revision);
    enableBlocks(mode);
  }
}
