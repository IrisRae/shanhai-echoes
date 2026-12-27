// Decode fly.ai connectome (FLYM meta + FLYW weights) -> sampled graph.json
// usage: node decode_connectome.mjs <metabin> <weightsdir> <outdir> [maxNodes] [maxEdges]
// note: the exported .bin files are gzip streams split across parts (weights.0+weights.1 = one stream)
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { join } from 'node:path';
import { gunzipSync } from 'node:zlib';

const [metaPath, weightsDir, outDir, nodeArg, edgeArg] = process.argv.slice(2);
const MAX_NODES = Number(nodeArg || 8000);
const MAX_EDGES = Number(edgeArg || 90000);
mkdirSync(outDir, { recursive: true });

const isGzip = b => b[0] === 0x1f && b[1] === 0x8b;

// ---------- meta ----------
const metaBuf = gunzipSync(readFileSync(metaPath));
if (metaBuf.subarray(0, 4).toString() !== 'FLYM') throw new Error('meta: not FLYM');
const mv = new DataView(metaBuf.buffer, metaBuf.byteOffset, metaBuf.byteLength);
const n = mv.getUint32(8, true);
const headLen = mv.getUint32(12, true);
const head = JSON.parse(new TextDecoder().decode(metaBuf.subarray(16, 16 + headLen)));
let at = 16 + headLen;
const typeIdx = new Uint16Array(metaBuf.buffer.slice(metaBuf.byteOffset + at, metaBuf.byteOffset + at + 2 * n)); at += 2 * n;
const classIdx = metaBuf.subarray(at, at + n); at += n;
const side = metaBuf.subarray(at, at + n);

// ---------- weights (concatenated gzip stream -> one FLYW) ----------
const parts = head.parts ?? ['weights.0.bin', 'weights.1.bin'];
const wRaw = Buffer.concat(parts.map(f => readFileSync(join(weightsDir, f))));
const wBuf = isGzip(wRaw) ? gunzipSync(wRaw) : wRaw;
if (wBuf.subarray(0, 4).toString() !== 'FLYW') throw new Error('weights: not FLYW');
const wv = new DataView(wBuf.buffer, wBuf.byteOffset, wBuf.byteLength);
const wn = wv.getUint32(8, true);
const nnz = wv.getUint32(12, true);
const lnMin = wv.getFloat32(16, true);
const bytes = new Uint8Array(wBuf.buffer, wBuf.byteOffset, wBuf.byteLength);
let p = 20;
const varint = () => { let x = 0, s = 0, b; do { b = bytes[p++]; x += (b & 0x7f) * 2 ** s; s += 7; } while (b & 0x80); return x; };
const colPtr = new Uint32Array(wn + 1);
for (let j = 0; j < wn; j++) colPtr[j + 1] = colPtr[j] + varint();
const rowIdx = new Uint32Array(nnz);
for (let j = 0; j < wn; j++) {
  let row = 0;
  for (let e = colPtr[j], first = true; e < colPtr[j + 1]; e++, first = false) row = first ? varint() : row + varint(), rowIdx[e] = row;
}
const code = bytes.subarray(p, p + nnz);
const lut = new Float32Array(256);
for (let q = 0; q < 128; q++) { const mag = Math.exp(lnMin * (1 - q / 127)); lut[q] = mag; lut[q | 0x80] = -mag; }
console.error(`meta n=${n} types=${head.types.length} classes=${head.superclasses.length} | weights n=${wn} nnz=${nnz}`);

// ---------- degrees ----------
const outDeg = new Uint32Array(n), inDeg = new Uint32Array(n);
for (let j = 0; j < wn; j++) outDeg[j] = colPtr[j + 1] - colPtr[j];
for (let e = 0; e < nnz; e++) inDeg[rowIdx[e]]++;
const deg = new Uint32Array(n);
for (let i = 0; i < n; i++) deg[i] = outDeg[i] + inDeg[i];

// ---------- selection: per-superclass top-degree + global top + random fill ----------
const chosen = new Set();
const perClass = new Map();
for (let i = 0; i < n; i++) { const c = classIdx[i]; (perClass.get(c) ?? perClass.set(c, []).get(c)).push(i); }
const quota = Math.max(20, Math.floor((MAX_NODES * 0.8) / perClass.size));
for (const ids of perClass.values()) { ids.sort((a, b) => deg[b] - deg[a]); for (let k = 0; k < Math.min(quota, ids.length); k++) chosen.add(ids[k]); }
const order = Array.from({ length: n }, (_, i) => i).sort((a, b) => deg[b] - deg[a]);
for (const i of order) { if (chosen.size >= MAX_NODES) break; chosen.add(i); }
let seed = 1234567;
const rnd = () => { seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0; return seed / 4294967296; };
while (chosen.size < Math.min(MAX_NODES, n)) chosen.add(Math.floor(rnd() * n));

const sel = new Uint8Array(n);
for (const i of chosen) sel[i] = 1;

// ---------- edges inside the sample ----------
const cand = [];
for (let j = 0; j < n; j++) {
  if (!sel[j]) continue;
  for (let e = colPtr[j]; e < colPtr[j + 1]; e++) {
    const t = rowIdx[e];
    if (sel[t]) cand.push([j, t, lut[code[e]]]);
  }
}
console.error(`candidate edges=${cand.length} (cap ${MAX_EDGES})`);
cand.sort((a, b) => Math.abs(b[2]) - Math.abs(a[2]));
const kept = cand.slice(0, MAX_EDGES);

// ---------- write ----------
const nodes = [];
for (let i = 0; i < n; i++) if (sel[i]) nodes.push({ id: i, type: head.types[typeIdx[i]], cls: head.superclasses[classIdx[i]], side: side[i], deg: deg[i] });
writeFileSync(join(outDir, 'graph.json'), JSON.stringify({
  source: { neurons: n, synapses: nnz },
  params: head.params, types: head.types, superclasses: head.superclasses,
  n: nodes.length, edges: kept.length, nodes, links: kept.map(([s, t, v]) => [s, t, Number(v.toFixed(5))])
}));
const hist = {};
for (const nd of nodes) hist[nd.cls] = (hist[nd.cls] || 0) + 1;
const sideHist = { unknown: 0, left: 0, right: 0 };
for (const nd of nodes) sideHist[side[nd.id] === 1 ? 'left' : side[nd.id] === 2 ? 'right' : 'unknown']++;
writeFileSync(join(outDir, 'stats.json'), JSON.stringify({ source: { neurons: n, synapses: nnz }, sampled: { nodes: nodes.length, edges: kept.length }, sides: sideHist, classes: hist }, null, 2));
console.log(JSON.stringify({ nodes: nodes.length, edges: kept.length, sides: sideHist, topClasses: Object.entries(hist).sort((a, b) => b[1] - a[1]).slice(0, 10) }, null, 1));
