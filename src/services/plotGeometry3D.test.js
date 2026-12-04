import assert from 'node:assert/strict';
import test from 'node:test';
import { describeMesh3D, renderPosition3D } from './plotGeometry3D.js';

const viewport = { x_min: 0, y_min: 0, z_min: 0, x_max: 10, y_max: 10, z_max: 10 };

test('maps LP x1, x2, x3 to Three.js X, Z, Y consistently', () => {
  assert.deepEqual(renderPosition3D([0, 0, 0], viewport), [-4, -4, -4]);
  assert.deepEqual(renderPosition3D([10, 10, 10], viewport), [4, 4, 4]);
  assert.deepEqual(renderPosition3D([5, 2.5, 7.5], viewport), [0, 2, -2]);
});

test('uses a uniform scale for differently sized coordinate ranges', () => {
  const large = { ...viewport, x_max: 100 };
  assert.deepEqual(renderPosition3D([50, 5, 5], large), [0, 0, 0]);
  assert.deepEqual(renderPosition3D([100, 5, 5], large), [4, 0, 0]);
  assert.deepEqual(renderPosition3D([50, 10, 5], large), [0, 0, 0.4]);
});

test('filters malformed face references without inventing vertices', () => {
  const data = {
    viewport,
    vertices: [[0,0,0], [10,0,0], [0,10,0]],
    faces: [
      { id: 'real', indices: [0, 1, 2], viewport: false },
      { id: 'invalid', indices: [0, 1, 4], viewport: false },
    ],
  };
  const result = describeMesh3D(data);
  assert.equal(result.faces.length, 1);
  assert.equal(result.faces[0].id, 'real');
  assert.equal(result.axis.length, 3);
});

test('rejects nonfinite coordinate payloads', () => {
  assert.equal(renderPosition3D([1, NaN, 1], viewport), null);
  assert.throws(() => describeMesh3D({
    viewport, vertices: [[1, Infinity, 2]], faces: [],
  }), /Invalid vertex/);
});
