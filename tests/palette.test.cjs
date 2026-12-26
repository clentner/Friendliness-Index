const assert = require('node:assert/strict');
const {test} = require('node:test');
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const source = readFileSync(require.resolve('../web/national/tiles.js'), 'utf8');
const {palettes, detailValue, colorIndex} = runInNewContext(
  source + '\n({palettes, detailValue, colorIndex})'
);
function rgb(z, index) {
  return [...new Uint8Array(palettes[z].buffer, 4 * index, 3)];
}

test('only the highest overview codes transition from crimson to magenta', () => {
  for (let z = 2; z <= 9; z++) {
    assert.deepEqual(rgb(z, 245), [240, 6, 44]);
    assert.deepEqual(rgb(z, 255), [255, 0, 173]);
  }
});

test('legacy packs end in red and extended scores retain detail through 100', () => {
  const grid = new Uint8Array([255]);
  for (let z = 10; z <= 12; z++) {
    const color = () => rgb(z, colorIndex(detailValue(grid, 0)));
    grid.high = undefined;
    assert.deepEqual(color(), [247, 39, 29]);
    grid.high = new Map([[0, 40]]);
    assert.deepEqual(color(), [240, 6, 44]);
    grid.high.set(0, 50);
    assert.deepEqual(color(), [255, 0, 173]);
    grid.high.set(0, 100);
    assert.deepEqual(color(), [255, 189, 220]);
    grid.high.set(0, 106.29);
    assert.deepEqual(color(), [255, 189, 220]);
  }
});
