import fs from "node:fs";
import path from "node:path";
import { inflateRawSync, gunzipSync } from "node:zlib";
import { fileURLToPath } from "node:url";

// Read only the explicitly selected entries. No downloaded programs are executed.
const archivePath = path.resolve(process.argv[2] ?? path.join(
  path.dirname(fileURLToPath(import.meta.url)), "..", "..", "fly.ai-main.zip"
));
const outputPath = path.resolve(process.argv[3] ?? path.join(
  path.dirname(fileURLToPath(import.meta.url)), "..", "Unity", "Assets", "Resources", "NautilusSignal.json"
));
const archive = fs.openSync(archivePath, "r");

function readAt(start, length) {
  const bytes = Buffer.allocUnsafe(length);
  if (fs.readSync(archive, bytes, 0, length, start) !== length) {
    throw new Error("Unexpected end of ZIP");
  }
  return bytes;
}

const length = fs.fstatSync(archive).size;
const tailLength = Math.min(length, 65557);
const tail = readAt(length - tailLength, tailLength);
const footer = tail.lastIndexOf(Buffer.from([0x50, 0x4b, 0x05, 0x06]));
if (footer < 0) throw new Error("ZIP central directory missing");
const central = readAt(tail.readUInt32LE(footer + 16), tail.readUInt32LE(footer + 12));
const entries = new Map();

for (let offset = 0; offset < central.length;) {
  if (central.readUInt32LE(offset) !== 0x02014b50) throw new Error("Invalid ZIP directory");
  const nameLength = central.readUInt16LE(offset + 28);
  const name = central.toString("utf8", offset + 46, offset + 46 + nameLength);
  entries.set(name, {
    compression: central.readUInt16LE(offset + 10),
    compressedLength: central.readUInt32LE(offset + 20),
    local: central.readUInt32LE(offset + 42),
  });
  offset += 46 + nameLength + central.readUInt16LE(offset + 30) + central.readUInt16LE(offset + 32);
}

function readZipEntry(name) {
  const entry = entries.get("fly.ai-main/world/public/connectome/" + name);
  if (!entry) throw new Error("Missing connectome entry: " + name);
  const header = readAt(entry.local, 30);
  const dataStart = entry.local + 30 + header.readUInt16LE(26) + header.readUInt16LE(28);
  const compressed = readAt(dataStart, entry.compressedLength);
  if (entry.compression === 0) return compressed;
  if (entry.compression === 8) return inflateRawSync(compressed);
  throw new Error("Unsupported ZIP compression: " + entry.compression);
}

const info = JSON.parse(readZipEntry("brain.json"));
const metaFile = readZipEntry("meta.bin");
const metadata = metaFile[0] === 0x1f ? gunzipSync(metaFile) : metaFile;
const n = metadata.readUInt32LE(8);
const headerLength = metadata.readUInt32LE(12);
const { types, params } = JSON.parse(metadata.toString("utf8", 16, 16 + headerLength));
const typeStart = 16 + headerLength;
const sides = metadata.subarray(typeStart + 3 * n, typeStart + 4 * n);
const packed = Buffer.concat(info.parts.map(readZipEntry));
fs.closeSync(archive);

if (metadata.toString("ascii", 0, 4) !== "FLYM" || info.neurons !== n) {
  throw new Error("Unexpected fly.ai metadata");
}

function readWeights() {
  const bytes = gunzipSync(packed);
  if (bytes.toString("ascii", 0, 4) !== "FLYW" || bytes.readUInt32LE(8) !== n) {
    throw new Error("Unexpected fly.ai weight format");
  }
  const nnz = bytes.readUInt32LE(12);
  const lnMin = bytes.readFloatLE(16);
  let offset = 20;
  function varint() {
    let value = bytes[offset++];
    if (value < 128) return value;
    value &= 127;
    let shift = 7;
    let byte;
    do {
      byte = bytes[offset++];
      value |= (byte & 127) << shift;
      shift += 7;
    } while (byte & 128);
    return value;
  }

  const pointer = new Uint32Array(n + 1);
  for (let i = 0; i < n; i++) pointer[i + 1] = pointer[i] + varint();
  if (pointer[n] !== nnz || nnz !== info.connections) throw new Error("Invalid synapse count");
  const target = new Uint32Array(nnz);
  for (let i = 0; i < n; i++) {
    let row = 0;
    for (let j = pointer[i]; j < pointer[i + 1]; j++) {
      row += varint();
      target[j] = row;
    }
  }
  if (offset + nnz !== bytes.length) throw new Error("Unexpected end of weight table");
  const codes = new Uint8Array(bytes.subarray(offset));
  const lookup = new Float32Array(256);
  for (let code = 0; code < 128; code++) {
    lookup[code] = Math.exp(lnMin * (1 - code / 127));
    lookup[code | 128] = -lookup[code];
  }
  return { pointer, target, codes, lookup };
}

const weight = readWeights();
const inputs = [];
const outputName = [
  "DNa02_L", "DNa02_R", "DNp01_L", "DNp01_R", "DNg100_L", "DNg100_R",
  "DNp02_L", "DNp02_R", "DNp11_L", "DNp11_R",
];
const outputCounts = new Uint32Array(outputName.length);
const readout = new Int16Array(n).fill(-1);
for (let i = 0; i < n; i++) {
  const type = types[metadata.readUInt16LE(typeStart + 2 * i)];
  const side = sides[i];
  if (side < 1 || side > 2) continue;
  if (type === "LPLC2" || type === "LC4" || type === "LC10a" || type === "LPLC1") {
    inputs.push({ index: i, side, gain: type === "LPLC2" || type === "LC4" ? 1 : 0.57 });
  }
  const channel = outputName.indexOf(type + (side === 1 ? "_L" : "_R"));
  if (channel >= 0) {
    readout[i] = channel;
    outputCounts[channel]++;
  }
}
if (inputs.length === 0 || outputCounts.some((count) => count === 0)) {
  throw new Error("Missing visual input or descending readout group");
}

const v = new Float32Array(n);
const current = new Float32Array(n);
const fired = new Uint32Array(n);
const sampleHz = 10;
const duration = 12;
const smooth = new Float64Array(outputName.length);
const hits = new Float64Array(outputName.length);
const history = [];
const decay = Math.exp(-params.dt / params.tau);
const alpha = Math.exp(-params.dt / 0.20);
const sampleSteps = Math.round(1 / (sampleHz * params.dt));
let firedCount = 0;
let seed = 64;

function random() {
  seed = (seed + 0x6d2b79f5) >>> 0;
  let value = seed;
  value = Math.imul(value ^ (value >>> 15), value | 1);
  value ^= value + Math.imul(value ^ (value >>> 7), value | 61);
  return ((value ^ (value >>> 14)) >>> 0) / 4294967296;
}

function bell(t, center, width) {
  return Math.exp(-0.5 * ((t - center) / width) ** 2);
}

// Scripted visual stimuli drive the digital connectome ahead of the animation run.
const simSteps = sampleSteps * sampleHz * duration;
for (let step = -2 * sampleSteps * sampleHz; step < simSteps; step++) {
  const t = step * params.dt;
  const left = 0.06 + 0.56 * bell(t, 2.0, 0.55) + 0.83 * bell(t, 7.3, 0.31);
  const right = 0.06 + 0.64 * bell(t, 4.4, 0.58) + 0.69 * bell(t, 9.8, 0.42);
  current.fill(0);
  hits.fill(0);
  for (let i = 0; i < firedCount; i++) {
    const j = fired[i];
    const end = weight.pointer[j + 1];
    for (let edge = weight.pointer[j]; edge < end; edge++) {
      current[weight.target[edge]] += weight.lookup[weight.codes[edge]];
    }
  }
  for (const input of inputs) {
    current[input.index] += input.gain * (input.side === 1 ? left : right) / params.gain;
  }
  firedCount = 0;
  for (let i = 0; i < n; i++) {
    let next = decay * v[i] + params.gain * current[i] + params.tonic;
    if (random() < params.noise_hz * params.dt) next += params.noise_amp;
    if (next >= 1) {
      fired[firedCount++] = i;
      const channel = readout[i];
      if (channel >= 0) hits[channel]++;
      next = 0;
    }
    v[i] = next;
  }
  for (let g = 0; g < smooth.length; g++) {
    smooth[g] = alpha * smooth[g] + (1 - alpha) * hits[g] / (outputCounts[g] * params.dt);
  }
  if (step >= 0 && step % sampleSteps === 0) history.push(Array.from(smooth));
}

const channels = history.map((h) => ({
  turn: h[1] - h[0] + (h[7] - h[6] + h[9] - h[8]) * 0.35,
  glow: (h[2] + h[3]) * 0.65 + (h[4] + h[5]) * 0.35,
  pulse: (h[6] + h[7] + h[8] + h[9]) * 0.25,
}));
const turnPeak = Math.max(...channels.map((sample) => Math.abs(sample.turn)));
const glowPeak = Math.max(...channels.map((sample) => sample.glow));
const pulsePeak = Math.max(...channels.map((sample) => sample.pulse));
if (!(turnPeak > 0 && glowPeak > 0 && pulsePeak > 0)) throw new Error("No usable digital readout activity");
const round = (x) => Math.round(10000 * x) / 10000;
const frames = channels.map((sample, index) => {
  const distanceToEnd = Math.min(index, channels.length - 1 - index);
  const edge = Math.min(1, distanceToEnd / 6);
  const fade = edge * edge * (3 - 2 * edge);
  return {
    turn: round(fade * Math.tanh(1.6 * sample.turn / turnPeak)),
    glow: round(0.1 + fade * 0.9 * Math.sqrt(sample.glow / glowPeak)),
    pulse: round(fade * Math.sqrt(sample.pulse / pulsePeak)),
  };
});

const result = {
  sampleHz,
  frames,
  source: {
    dataset: "MaleCNS v1.0",
    simulator: "fly.ai browser connectome format; local deterministic LIF reproduction",
    license: "CC BY 4.0 (data); MIT (fly.ai code)",
    neurons: n,
    connections: info.connections,
    seed: 64,
    description: "Fixed visual stimulus sequence; normalized descending group activity; loop ends faded.",
  },
};
fs.mkdirSync(path.dirname(outputPath), { recursive: true });
fs.writeFileSync(outputPath, JSON.stringify(result) + "\n");
console.log(JSON.stringify({ outputPath, samples: frames.length, sampleHz, visualInputs: inputs.length, outputName,
  outputCounts: [...outputCounts], peaksHz: { turnPeak, glowPeak, pulsePeak }, rssMiB: Math.round(process.memoryUsage().rss / 1048576) }));

