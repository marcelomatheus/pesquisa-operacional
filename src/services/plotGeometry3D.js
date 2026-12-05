/** Pure, testable transformation between backend [x1,x2,x3] and Three.js [X, Z, Y]. */
export function renderPosition3D(point, viewport) {
  if (!Array.isArray(point) || point.length !== 3 || !point.every(Number.isFinite)) return null;
  const min = [viewport.x_min, viewport.y_min, viewport.z_min];
  const max = [viewport.x_max, viewport.y_max, viewport.z_max];
  if (![...min, ...max].every(Number.isFinite)) return null;
  const extent = Math.max(1e-8, ...max.map((v, i) => v - min[i]));
  const scaled = point.map((v, i) => 8 * (v - (min[i] + max[i]) / 2) / extent);
  return [scaled[0], scaled[2], scaled[1]];
}
export function describeMesh3D(data) {
  if (!data || !Array.isArray(data.vertices) || !Array.isArray(data.faces) || !data.viewport) {
    throw new Error('Invalid 3D geometry response');
  }
  const project = v => renderPosition3D(v, data.viewport);
  const vertices = data.vertices.map(project);
  if (vertices.some(v => !v)) throw new Error('Invalid vertex coordinates');
  const faces = data.faces.filter(f => f.indices.length >= 3 &&
    f.indices.every(i => Number.isInteger(i) && i >= 0 && i < vertices.length));
  const axis = [
    [[-4.5, -4.5, -4.5], [4.5, -4.5, -4.5]],
    [[-4.5, -4.5, -4.5], [-4.5, -4.5, 4.5]],
    [[-4.5, -4.5, -4.5], [-4.5, 4.5, -4.5]],
  ];
  return { vertices, project, faces, axis };
}
