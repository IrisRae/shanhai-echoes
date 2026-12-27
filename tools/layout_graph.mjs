// Build an anatomically-suggestive 3D layout for the sampled connectome.
// usage: node layout_graph.mjs <graph.json> <out.json>
import { readFileSync, writeFileSync } from 'node:fs';

const [graphPath, outPath] = process.argv.slice(2);
const g = JSON.parse(readFileSync(graphPath, 'utf8'));

// anchors: [x, y, z, radius] in metres (y up, z forward). x is mirrored by side.
const A = {
  cb_intrinsic:      [0.00, 0.95,  0.02, 0.150],
  cb_sensory:        [0.00, 1.03,  0.13, 0.065],
  cb_motor:          [0.00, 0.86,  0.05, 0.065],
  cb_endocrine:      [0.00, 0.84, -0.02, 0.045],
  cb_efferent:       [0.00, 0.83,  0.00, 0.040],
  cb_sensory_tbc:    [0.00, 1.01,  0.16, 0.040],
  ol_intrinsic:      [0.215, 0.95, 0.06, 0.115],
  ol_sensory:        [0.330, 0.96, 0.10, 0.050],
  visual_projection: [0.120, 0.97, 0.11, 0.060],
  visual_centrifugal:[0.140, 0.99, 0.09, 0.045],
  descending_neuron: [0.00, 0.735, -0.02, 0.070],
  descending_neuron_tbc: [0.00, 0.72, -0.03, 0.035],
  ascending_neuron:  [0.00, 0.800, -0.07, 0.060],
  sensory_ascending: [0.00, 0.780, -0.10, 0.045],
  efferent_ascending:[0.00, 0.770, -0.09, 0.035],
  sensory_descending:[0.00, 0.760,  0.02, 0.035],
  efferent_descending:[0.00, 0.750,  0.00, 0.030],
  vnc_intrinsic:     [0.00, 0.560, -0.11, 0.110],
  vnc_sensory:       [0.00, 0.540, -0.15, 0.050],
  vnc_motor:         [0.00, 0.500, -0.13, 0.050],
  vnc_efferent:      [0.00, 0.485, -0.15, 0.040],
  vnc_endocrine:     [0.00, 0.470, -0.11, 0.035],
  vnc_tbc:           [0.00, 0.520, -0.18, 0.040],
  vnc_sensory_tbc:   [0.00, 0.510, -0.19, 0.035],
  ENS:               [0.00, 0.620, -0.16, 0.060],
};
const FALLBACK = [0, 0.9, 0, 0.09];

let seed = 20261123;
const rnd = () => { seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0; return seed / 4294967296; };
const gauss = () => { const u = Math.max(rnd(), 1e-6), v = rnd(); return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v); };

const nodes = g.nodes.map(nd => {
  const a = A[nd.cls] ?? FALLBACK;
  const mirror = nd.side === 1 ? 1 : nd.side === 2 ? -1 : (rnd() < 0.5 ? 1 : -1);
  const spread = Math.cbrt(Math.max(nd.deg, 1)) * 0.012;
  const r = a[3] * (0.55 + 0.45 * Math.abs(gauss()) / 1.4);
  const th = rnd() * Math.PI * 2, ph = Math.acos(2 * rnd() - 1);
  return {
    id: nd.id, cls: nd.cls, side: nd.side, deg: nd.deg,
    x: a[0] * mirror + r * Math.sin(ph) * Math.cos(th) + spread * gauss() * 0.25,
    y: a[1] + r * Math.cos(ph) * 0.85 + spread * gauss() * 0.25,
    z: a[2] + r * Math.sin(ph) * Math.sin(th) + spread * gauss() * 0.25,
  };
});

// light relaxation: push apart only the closest neighbours, keep the anatomy
const CELL = 0.045;
for (let iter = 0; iter < 12; iter++) {
  const grid = new Map();
  const key = (x, y, z) => `${x},${y},${z}`;
  for (const nd of nodes) {
    const k = key(Math.floor(nd.x / CELL), Math.floor(nd.y / CELL), Math.floor(nd.z / CELL));
    (grid.get(k) ?? grid.set(k, []).get(k)).push(nd);
  }
  for (const nd of nodes) {
    const cx = Math.floor(nd.x / CELL), cy = Math.floor(nd.y / CELL), cz = Math.floor(nd.z / CELL);
    for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) for (let dz = -1; dz <= 1; dz++) {
      const bucket = grid.get(key(cx + dx, cy + dy, cz + dz));
      if (!bucket) continue;
      for (const o of bucket) {
        if (o === nd) continue;
        let vx = nd.x - o.x, vy = nd.y - o.y, vz = nd.z - o.z;
        const d2 = vx * vx + vy * vy + vz * vz;
        const minD = 0.012;
        if (d2 > 1e-9 && d2 < minD * minD) {
          const d = Math.sqrt(d2), push = (minD - d) * 0.35 / d;
          nd.x += vx * push; nd.y += vy * push; nd.z += vz * push;
        }
      }
    }
  }
}

const idx = new Map(nodes.map((nd, i) => [nd.id, i]));
const links = [];
for (const [s, t, w] of g.links) {
  const a = idx.get(s), b = idx.get(t);
  if (a !== undefined && b !== undefined) links.push([a, b, w]);
}
writeFileSync(outPath, JSON.stringify({
  units: 'metres', center: [0, 0.78, -0.02],
  nodes: nodes.map(nd => ({ id: nd.id, cls: nd.cls, side: nd.side, deg: nd.deg, p: [Number(nd.x.toFixed(4)), Number(nd.y.toFixed(4)), Number(nd.z.toFixed(4))] })),
  links,
}));
const xs = nodes.map(n => n.x), ys = nodes.map(n => n.y), zs = nodes.map(n => n.z);
console.log(JSON.stringify({ nodes: nodes.length, links: links.length, bbox: { x: [Math.min(...xs).toFixed(3), Math.max(...xs).toFixed(3)], y: [Math.min(...ys).toFixed(3), Math.max(...ys).toFixed(3)], z: [Math.min(...zs).toFixed(3), Math.max(...zs).toFixed(3)] } }, null, 1));
