import { useEffect, useMemo, useRef, useState } from 'react';
import { Canvas, useThree } from '@react-three/fiber';
import * as THREE from 'three';
import { Maximize2, RotateCcw } from 'lucide-react';
import { displayNumber } from '../services/solverApi';
import { describeMesh3D, renderPosition3D } from '../services/plotGeometry3D';

const FACE_COLORS = ['#41b4cd', '#8b77e7', '#65bca9', '#ecb46e', '#7399dc', '#d585a5'];
const LIGHT_BG = '#0b1425';

function CameraRig({ orbit }) {
  const { camera, invalidate } = useThree();
  useEffect(() => {
    const { azimuth, elevation, distance } = orbit;
    camera.position.set(
      distance * Math.cos(elevation) * Math.cos(azimuth),
      distance * Math.sin(elevation),
      distance * Math.cos(elevation) * Math.sin(azimuth),
    );
    camera.lookAt(0, 0, 0);
    camera.updateProjectionMatrix();
    invalidate();
  }, [camera, invalidate, orbit]);
  return null;
}

function Segments({ lines, color, opacity = 1, width = 1 }) {
  const positions = useMemo(() => new Float32Array(lines.flatMap(([a, b]) => [...a, ...b])), [lines]);
  if (!lines.length) return null;
  return <lineSegments>
    <bufferGeometry>
      <bufferAttribute attach="attributes-position" args={[positions, 3]} />
    </bufferGeometry>
    <lineBasicMaterial color={color} transparent opacity={opacity} linewidth={width} depthTest={false} />
  </lineSegments>;
}

function Face({ points, color, transparent, selected, onClick }) {
  const positions = useMemo(() => {
    const values = [];
    for (let i = 1; i < points.length - 1; i++) {
      values.push(...points[0], ...points[i], ...points[i + 1]);
    }
    return new Float32Array(values);
  }, [points]);
  if (points.length < 3) return null;
  return <mesh onClick={e => { e.stopPropagation(); onClick(); }}>
    <bufferGeometry>
      <bufferAttribute attach="attributes-position" args={[positions, 3]} />
      <bufferAttribute attach="attributes-normal" args={[new Float32Array(positions.length), 3]} />
    </bufferGeometry>
    <meshBasicMaterial color={color} side={THREE.DoubleSide} transparent
      opacity={selected ? 0.68 : transparent ? 0.07 : 0.24} depthWrite={false} />
  </mesh>;
}

function Dot({ point, color, size = 0.11 }) {
  if (!point) return null;
  return <mesh position={point}>
    <sphereGeometry args={[size, 12, 10]} />
    <meshBasicMaterial color={color} depthTest={false} />
  </mesh>;
}

function GeometryScene({ data, layers, focus, setFocus, orbit, integerPoint }) {
  const prepared = useMemo(() => describeMesh3D(data), [data]);
  const { project, vertices, axis } = prepared;
  const renderedFaces = prepared.faces.filter(face => face.viewport ? layers.region : layers.constraints || layers.region);
  const lines = layers.edges ? data.edges.map(([a, b]) => [vertices[a], vertices[b]]) : [];
  const originalPoints = layers.vertices ? data.true_vertices.map(project) : [];
  const optimum = layers.optimum && data.optimal_point ? project(data.optimal_point) : null;
  const integer = layers.integer && integerPoint ? project(integerPoint) : null;
  return <>
    <color attach="background" args={[LIGHT_BG]} />
    <CameraRig orbit={orbit} />
    <ambientLight intensity={0.7} />
    <gridHelper args={[8, 8, '#394965', '#20324e']} position={[0, -4, 0]} />
    <Segments lines={axis} color="#7384b3" opacity={0.75} />
    {renderedFaces.map((face, i) => <Face key={face.id + '-' + i}
      points={face.indices.map(index => vertices[index])}
      color={face.viewport ? '#77849c' : FACE_COLORS[i % FACE_COLORS.length]}
      transparent={face.viewport}
      selected={focus === face.id}
      onClick={() => setFocus(face.id)} />)}
    <Segments lines={lines} color="#6fe5d6" opacity={0.9} />
    {originalPoints.map((point, i) => <Dot key={i} point={point} color="#b7e7e9" size={0.06}/>)}
    <Dot point={optimum} color="#f1cd68" size={0.15}/>
    <Dot point={integer} color="#dd8cff" size={0.13}/>
  </>;
}

const INITIAL_ORBIT = { azimuth: 0.7, elevation: 0.48, distance: 12 };

export function OptimizationPlot3D({ geometry, model, integerTask }) {
  const [orbit, setOrbit] = useState(INITIAL_ORBIT);
  const [focus, setFocus] = useState(null);
  const [layers, setLayers] = useState({ region: true, constraints: true, edges: true, vertices: true, optimum: true, integer: true });
  const dragging = useRef(null);
  const [webglAvailable, setWebglAvailable] = useState(() => {
    try {
      const canvas = document.createElement('canvas');
      return Boolean(canvas.getContext('webgl2') || canvas.getContext('webgl'));
    } catch { return false; }
  });
  const integerPoint = integerTask?.state === 'success' && integerTask.data?.variables
    ? model.variables.map(v => Number(integerTask.data.variables[v.id])) : null;
  const canDisplayInteger = integerPoint?.every(Number.isFinite);
  const active = geometry.constraints.find(c => c.id === focus);
  const onPointerDown = e => {
    if (e.button !== 0) return;
    dragging.current = { x: e.clientX, y: e.clientY, id: e.pointerId };
  };
  const onPointerMove = e => {
    if (!dragging.current || dragging.current.id !== e.pointerId) return;
    const dx = e.clientX - dragging.current.x, dy = e.clientY - dragging.current.y;
    dragging.current = { ...dragging.current, x: e.clientX, y: e.clientY };
    setOrbit(previous => ({
      ...previous, azimuth: previous.azimuth - dx * .007,
      elevation: Math.min(1.45, Math.max(-1.45, previous.elevation + dy * .007)),
    }));
  };
  const toggle = key => setLayers(current => ({ ...current, [key]: !current[key] }));
  return <div className="geometry-3d">
    <div className="geometry-3d__toolbar">
      <div><strong>Região viável 3D</strong>
        <small>Arraste para girar · role para aproximar · clique em uma face para inspecionar</small></div>
      <button type="button" onClick={() => { setOrbit(INITIAL_ORBIT); setFocus(null); }}><RotateCcw size={15}/> Restaurar vista</button>
    </div>
    <div className="geometry-3d__viewport" onPointerDown={onPointerDown} onPointerMove={onPointerMove}
      onPointerUp={() => { dragging.current = null; }} onPointerCancel={() => { dragging.current = null; }}
      onPointerLeave={() => { dragging.current = null; }}
      onWheel={e => { e.preventDefault(); setOrbit(prev => ({ ...prev, distance: Math.max(5, Math.min(30, prev.distance * (e.deltaY > 0 ? 1.09 : .91))) })); }}>
      {webglAvailable ? <Canvas frameloop="demand" dpr={[1, 1.75]} camera={{ fov: 48, near: 0.01, far: 100, position: [8, 8, 8] }}
        onCreated={({ gl }) => { gl.setClearColor(LIGHT_BG); }}>
        <GeometryScene data={geometry} layers={layers} focus={focus} setFocus={setFocus}
          orbit={orbit} integerPoint={canDisplayInteger ? integerPoint : null} />
      </Canvas> : <div className="geometry-3d__fallback" role="status">
        <Maximize2 size={26}/><strong>WebGL indisponível</strong>
        <p>O navegador não permite gráficos 3D. Consulte os vértices e o resultado matemático abaixo.</p></div>}
      <div className="geometry-3d__axis-legend" aria-label="Eixos cartesianos">
        <span>{model.variables[0]?.id} · horizontal</span><span>{model.variables[1]?.id} · profundidade</span><span>{model.variables[2]?.id} · vertical</span>
      </div>
    </div>
    <div className="geometry-3d__controls">
      {Object.entries({ region: 'Sólido', constraints: 'Planos das restrições', edges: 'Arestas', vertices: 'Vértices', optimum: 'Ótimo contínuo', integer: 'Ótimo inteiro' })
        .map(([key, label]) => <label key={key}><input type="checkbox" checked={layers[key]} onChange={() => toggle(key)} />{label}</label>)}
    </div>
    {active && <div className="geometry-3d__selection" role="status">
      <strong>{active.id}</strong> · {active.coefficients.map((v, i) => displayNumber(v) + model.variables[i].id).join(' + ')}
      {' '}{({ le: '≤', ge: '≥', eq: '=' })[active.operator]} {displayNumber(active.rhs)}
      <button type="button" onClick={() => setFocus(null)}>Limpar seleção</button>
    </div>}
    <div className="geometry-3d__stats">
      <span><small>Tipo</small><strong>{geometry.region_type}</strong></span>
      <span><small>Dimensão</small><strong>{geometry.dimension ?? '—'}</strong></span>
      <span><small>Vértices no recorte</small><strong>{geometry.vertices.length}</strong></span>
      <span><small>Ótimo contínuo</small><strong>{geometry.optimal_value == null ? '—' : 'Z = ' + displayNumber(geometry.optimal_value)}</strong></span>
    </div>
    {geometry.clipped && <p className="geometry-3d__warning" role="status">
      A região viável é ilimitada. As faces de fechamento foram introduzidas apenas pelo recorte visual.
    </p>}
    {geometry.dimension !== 3 && <p className="geometry-3d__warning" role="status">
      O conjunto viável possui dimensão {geometry.dimension}. Não existe volume tridimensional preenchido neste caso.
    </p>}
    <details><summary>Coordenadas dos vértices calculados</summary>
      <div className="geometry-3d__table-wrap"><table><thead><tr><th>Vértice</th><th>{model.variables[0].id}</th><th>{model.variables[1].id}</th><th>{model.variables[2].id}</th></tr></thead>
        <tbody>{geometry.vertices.map((v, i) => <tr key={i}><th>V{i+1}</th>{v.map((value, j) => <td key={j}>{displayNumber(value)}</td>)}</tr>)}</tbody></table></div>
    </details>
  </div>;
}
