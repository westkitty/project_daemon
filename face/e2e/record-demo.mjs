// Records the scripted demo with Playwright, then adds the exact Piper audio with ffmpeg.
//
// Playwright video has no sound, so:
//  1. the page flashes white once (a sync marker) and logs performance.now() for it;
//  2. every utterance logs the performance.now() at which its audio starts on the Web Audio clock;
//  3. we find the flash frame in the video, place each WAV at (flash + offset), and mux.
//  4. we then measure sync *from the finished clip*: mouth height in the video vs the audio envelope.
//
// Usage: node record-demo.mjs [outDir]   (expects the face server on FACE_URL, default http://127.0.0.1:8777)
import { chromium } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { parseWav, rmsAt, pearson, bestLag } from './lib.mjs';

const BASE = process.env.FACE_URL || 'http://127.0.0.1:8777';
const OUT = path.resolve(process.argv[2] || 'demo-out');
const W = 960, H = 960;
fs.mkdirSync(OUT, { recursive: true });
const tmp = fs.mkdtempSync(path.join(OUT, '.rec-'));

const browser = await chromium.launch({ args: ['--autoplay-policy=no-user-gesture-required'] });
const ctx = await browser.newContext({ viewport: { width: W, height: H }, recordVideo: { dir: tmp, size: { width: W, height: H } } });
const page = await ctx.newPage();
await page.goto(`${BASE}/?debug=1&clean=1`);
await page.waitForFunction(() => window.__face && __face.events.some((e) => e.type === 'ws-open'));
await page.waitForTimeout(1200);
const flashAt = await page.evaluate(() => __face.flash());
await page.waitForTimeout(600);
await page.evaluate(() => fetch('/api/demo', { method: 'POST', headers: { 'content-type': 'application/json' }, body: '{"loop":false}' }));
await page.waitForFunction(() => __face.events.filter((e) => e.type === 'speak-end').length >= 6, null, { timeout: 120000 });
await page.waitForTimeout(2500);
const events = await page.evaluate(() => __face.events.filter((e) => e.type === 'speak-start'));
const samples = await page.evaluate(() => __face.samples.map((s) => [s.pt, s.open]));
const mouthBox = await page.evaluate(() => {
  const r = document.getElementById('face').getBoundingClientRect(), s = r.width / 400;
  const even = (n) => Math.round(n / 2) * 2;   // yuv420 crops must be even, or rows misalign
  return { x: even(r.left + 150 * s), y: even(r.top + 280 * s), w: even(100 * s), h: even(110 * s) };
});
// fetch the exact WAVs that were played
const wavs = [];
for (const e of events) {
  const buf = Buffer.from(await (await page.request.get(`${BASE}/api/audio/${e.id}.wav`)).body());
  const f = path.join(tmp, `${e.id}.wav`); fs.writeFileSync(f, buf);
  wavs.push({ ...e, file: f, wav: parseWav(buf) });
}
const video = page.video();
await ctx.close(); await browser.close();
const webm = await video.path();

// --- find the flash frame (mean luma spikes) ---
const ff = (args) => execFileSync('ffmpeg', ['-hide_banner', '-loglevel', 'error', ...args], { maxBuffer: 1 << 28 });
const stats = execFileSync('ffprobe', ['-v', 'error', '-f', 'lavfi', '-i', `movie=${webm},signalstats`, '-show_entries', 'frame=pts_time:frame_tags=lavfi.signalstats.YAVG', '-of', 'csv=p=0'], { maxBuffer: 1 << 28 }).toString();
const rows = stats.trim().split('\n').map((l) => l.split(',').map(Number)).filter((r) => r.length === 2 && !isNaN(r[0]));
const flashRow = rows.find((r) => r[1] > 180);
if (!flashRow) throw new Error('sync flash not found in video');
const tFlash = flashRow[0];
console.log('flash at video t =', tFlash);

// --- build the audio track: each WAV delayed to its start time in the video ---
const inputs = [], filters = [];
wavs.forEach((w, i) => {
  const at = tFlash + (w.perfStart - flashAt) / 1000;
  w.videoT = at;
  inputs.push('-i', w.file);
  filters.push(`[${i + 1}:a]aresample=48000,adelay=${Math.round(at * 1000)}:all=1[a${i}]`);
});
const mix = filters.join(';') + ';' + wavs.map((_, i) => `[a${i}]`).join('') + `amix=inputs=${wavs.length}:normalize=0:dropout_transition=0,alimiter=limit=0.89:level=false[aout]`;
const mp4 = path.join(OUT, 'daemon-face-demo.mp4');
// trim the flash itself out of the final clip (start 0.4 s after it)
const trimStart = tFlash + 0.4;
ff(['-y', '-i', webm, ...inputs, '-filter_complex', mix + `;[0:v]fps=30,trim=start=${trimStart},setpts=PTS-STARTPTS[v];[aout]atrim=start=${trimStart},asetpts=PTS-STARTPTS[a]`,
  '-map', '[v]', '-map', '[a]', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '20', '-c:a', 'aac', '-b:a', '160k', '-shortest', mp4]);
console.log('wrote', mp4);

// --- verify sync from the finished file: mouth opening (pixels) vs audio loudness ---
const { x, y, w, h } = mouthBox;
const raw = ff(['-i', mp4, '-vf', `crop=${w}:${h}:${x}:${y},format=gray`, '-f', 'rawvideo', '-']);
const frameSize = w * h, nFrames = Math.floor(raw.length / frameSize);
const height = [];
for (let f = 0; f < nFrames; f++) {
  let top = -1, bot = -1;
  const cx0 = Math.floor(w * .35), cx1 = Math.floor(w * .65);
  for (let r = 0; r < Math.floor(h * .8); r++) {   // skip the face-plate outline at the bottom
    let bright = false;
    for (let c = cx0; c < cx1 && !bright; c++) if (raw[f * frameSize + r * w + c] > 120) bright = true;
    if (bright) { if (top < 0) top = r; bot = r; }
  }
  height.push(top < 0 ? 0 : bot - top);
}
const pcm = execFileSync('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-i', mp4, '-vn', '-ac', '1', '-ar', '16000', '-f', 's16le', '-'], { maxBuffer: 1 << 28 });
const audio = { sr: 16000, pcm: new Int16Array(pcm.buffer, pcm.byteOffset, pcm.length / 2) };
// only frames while someone is speaking
const speaking = (t) => wavs.some((wv) => { const a = wv.videoT - trimStart; return t >= a && t <= a + wv.duration; });
const times = [], hs = [];
for (let f = 0; f < nFrames; f++) { const t = f / 30; if (speaking(t)) { times.push(t); hs.push(height[f]); } }
const r0 = pearson(hs, times.map((t) => rmsAt(audio, t, 0.04)));
const lag = bestLag(times, hs, (t) => rmsAt(audio, t, 0.04), 0.3, 1 / 60);
// video vs what the page actually drew (validates the flash-based clock mapping)
const perfOf = (t) => flashAt + (t + trimStart - tFlash) * 1000;
function renderedAt(pt) {
  let lo = 0, hi = samples.length - 1;
  if (!samples.length || pt < samples[0][0] - 50 || pt > samples[hi][0] + 50) return null;
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (samples[m][0] <= pt) lo = m; else hi = m; }
  if (Math.min(Math.abs(samples[lo][0] - pt), Math.abs(samples[hi][0] - pt)) > 50) return null;
  const [t0, o0] = samples[lo], [t1, o1] = samples[hi];
  return t1 === t0 ? o0 : o0 + (o1 - o0) * (pt - t0) / (t1 - t0);
}
let vr = { off: 0, r: -2 };
for (let off = -0.3; off <= 0.3 + 1e-9; off += 1 / 60) {
  const xs = [], ys = [];
  for (let f = 0; f < nFrames; f++) { const o = renderedAt(perfOf(f / 30 + off)); if (o !== null) { xs.push(height[f]); ys.push(o); } }
  const r = pearson(xs, ys); if (r > vr.r) vr = { off: +off.toFixed(3), r: +r.toFixed(3), n: xs.length };
}
const report = { clip: mp4, seconds: +(nFrames / 30).toFixed(2), frames: nFrames, utterances: wavs.map((v) => ({ id: v.id, text: v.text, start_in_clip_s: +(v.videoT - trimStart).toFixed(3), duration_s: +v.duration.toFixed(3) })),
  video_vs_rendered: { method: 'mouth height in video vs mouth openness the page logged, by perf clock', best_offset_s: vr.off, r: vr.r, frames: vr.n },
  sync_check: { method: 'mouth height in video pixels vs RMS of the muxed audio, speaking frames only', frames: hs.length, pearson_at_zero_lag: +r0.toFixed(3), best_lag_s: +lag.lag.toFixed(3), r_at_best_lag: +lag.r.toFixed(3), note: 'negative lag = mouth moves before the sound (intended ~25 ms anticipation)' } };
fs.writeFileSync(path.join(OUT, 'demo-sync-report.json'), JSON.stringify(report, null, 2));
console.log(JSON.stringify(report.video_vs_rendered)); console.log(JSON.stringify(report.sync_check));
fs.rmSync(tmp, { recursive: true, force: true });
