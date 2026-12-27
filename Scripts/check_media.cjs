const fs = require('node:fs');
const path = require('node:path');

function boxes(buffer, start = 0, end = buffer.length) {
  const output = [];
  for (let offset = start; offset + 8 <= end;) {
    const type = buffer.toString('ascii', offset + 4, offset + 8);
    let size = buffer.readUInt32BE(offset);
    let header = 8;
    if (size === 1) {
      size = Number(buffer.readBigUInt64BE(offset + 8));
      header = 16;
    }
    if (size === 0) size = end - offset;
    if (size < header || offset + size > end) throw new Error('Invalid MP4 box: ' + type);
    output.push({type, start: offset + header, end: offset + size});
    offset += size;
  }
  return output;
}

function movieMetadata(file) {
  const handle = fs.openSync(file, 'r');
  const header = Buffer.alloc(16);
  let movie;
  try {
    const length = fs.fstatSync(handle).size;
    for (let offset = 0; offset + 8 <= length;) {
      fs.readSync(handle, header, 0, 16, offset);
      const type = header.toString('ascii', 4, 8);
      const size32 = header.readUInt32BE(0);
      const headSize = size32 === 1 ? 16 : 8;
      const size = size32 === 1 ? Number(header.readBigUInt64BE(8)) : size32 || length - offset;
      if (size < headSize || offset + size > length) throw new Error('Invalid MP4 size');
      if (type === 'moov') {
        if (size > 64 * 1024 * 1024) throw new Error('Unexpectedly large MP4 metadata');
        movie = Buffer.alloc(size - headSize);
        fs.readSync(handle, movie, 0, movie.length, offset + headSize);
        break;
      }
      offset += size;
    }
  } finally {
    fs.closeSync(handle);
  }
  if (!movie) throw new Error('MP4 moov box not found');

  const root = boxes(movie);
  const mvhd = root.find(box => box.type === 'mvhd');
  if (!mvhd) throw new Error('MP4 duration missing');
  const at = mvhd.start;
  const v1 = movie[at] === 1;
  const timescale = movie.readUInt32BE(at + (v1 ? 20 : 12));
  const duration = v1 ? Number(movie.readBigUInt64BE(at + 24)) : movie.readUInt32BE(at + 16);
  for (const track of root.filter(box => box.type === 'trak')) {
    const contents = boxes(movie, track.start, track.end);
    const tkhd = contents.find(box => box.type === 'tkhd');
    const mdia = contents.find(box => box.type === 'mdia');
    if (!tkhd || !mdia) continue;
    const media = boxes(movie, mdia.start, mdia.end);
    const handler = media.find(box => box.type === 'hdlr');
    if (!handler || movie.toString('ascii', handler.start + 8, handler.start + 12) !== 'vide') continue;
    return {width: movie.readUInt32BE(tkhd.end - 8) / 65536,
            height: movie.readUInt32BE(tkhd.end - 4) / 65536,
            seconds: duration / timescale};
  }
  throw new Error('MP4 video track missing');
}

function pngSize(file) {
  const handle = fs.openSync(file, 'r');
  const header = Buffer.alloc(24);
  try { fs.readSync(handle, header, 0, header.length, 0); }
  finally { fs.closeSync(handle); }
  if (header.subarray(0, 8).toString('hex') !== '89504e470d0a1a0a') {
    throw new Error('Invalid PNG: ' + file);
  }
  return {width: header.readUInt32BE(16), height: header.readUInt32BE(20)};
}

const [video, stillFolder, resultFile] = process.argv.slice(2);
if (!video || !stillFolder || !resultFile) {
  throw new Error('Usage: node check_media.cjs demo.mp4 render-folder result.json');
}
const movie = movieMetadata(video);
const stills = fs.readdirSync(stillFolder, {withFileTypes: true})
  .filter(entry => entry.isFile() && /\.png$/i.test(entry.name))
  .map(entry => ({name: entry.name, ...pngSize(path.join(stillFolder, entry.name))}))
  .sort((a, b) => a.name.localeCompare(b.name));
const highRes = ({width, height}) => width >= 1920 && height >= 1080;
const result = {movie, stills, compliantVideo: highRes(movie) && movie.seconds >= 60 && movie.seconds <= 120,
                compliantStillCount: stills.filter(highRes).length};
fs.writeFileSync(resultFile, JSON.stringify(result, null, 2) + '\n');
console.log(JSON.stringify(result, null, 2));
if (!result.compliantVideo || result.compliantStillCount < 6) process.exitCode = 1;
