import { test, expect } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';
import { parseWav, rmsAt, pearson, bestLag } from './lib.mjs';

const OUT = process.env.OUT_DIR || path.resolve('test-results/artifacts');
fs.mkdirSync(OUT, { recursive: true });
const MOODS = ['calm', 'curious', 'irritated', 'delighted', 'uneasy', 'asleep'];
const results = {};
const post = (page, url, body) => page.evaluate(([u, b]) => fetch(u, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(b) }).then((r) => r.json()), [url, body]);

async function open(page, q = '') {
  await page.goto('/?debug=1' + q);
  await page.waitForFunction(() => window.__face && __face.events.some((e) => e.type === 'ws-open'));
  await page.waitForTimeout(300);
}

test.afterAll(() => fs.writeFileSync(path.join(OUT, 'e2e-results.json'), JSON.stringify(results, null, 2)));

test('every mood renders distinctly', async ({ page }) => {
  await open(page, '&clean=1');
  const sig = {};
  for (const m of MOODS) {
    await post(page, '/api/mood', { mood: m });
    await page.waitForTimeout(1800);   // mood transitions ease over ~1 s
    await expect(page.locator('body')).toHaveAttribute('data-mood', m);
    const s = await page.evaluate(() => ({
      cur: __face.state.cur,
      glow: getComputedStyle(document.documentElement).getPropertyValue('--glow').trim(),
      browL: document.getElementById('browL').getAttribute('d'),
      lips: document.getElementById('mouthLips').getAttribute('d'),
      pupil: document.getElementById('pupilL').getAttribute('ry'),
      zzz: document.querySelectorAll('#zzz text').length,
    }));
    sig[m] = s;
    await page.screenshot({ path: path.join(OUT, `mood-${m}.png`) });
  }
  // the six moods have six different colours and brow/mouth shapes
  expect(new Set(MOODS.map((m) => sig[m].glow)).size).toBe(6);
  expect(new Set(MOODS.map((m) => sig[m].browL)).size).toBe(6);
  expect(sig.irritated.cur.browInner).toBeGreaterThan(10);   // brows knit down
  expect(sig.irritated.cur.slit).toBeGreaterThan(.8);        // slit pupils
  expect(sig.delighted.cur.smile).toBeGreaterThan(.85);
  expect(sig.uneasy.cur.browInner).toBeLessThan(-10);        // worried brows
  expect(sig.curious.cur.pupil).toBeGreaterThan(1.25);
  expect(sig.asleep.cur.eyeOpen).toBeLessThan(.05);
  expect(sig.asleep.zzz).toBeGreaterThan(0);
  results.moods = Object.fromEntries(MOODS.map((m) => [m, { glow: sig[m].glow, ...Object.fromEntries(['browY', 'browInner', 'eyeOpen', 'pupil', 'slit', 'smile'].map((k) => [k, +sig[m].cur[k].toFixed(2)])) }]));
});

test('idle: blinks, saccades and breathing happen on their own', async ({ page }) => {
  await open(page);
  await post(page, '/api/mood', { mood: 'calm' });
  const t0 = await page.evaluate(() => performance.now());
  const h1 = await page.locator('#head').getAttribute('transform');
  await page.waitForTimeout(8000);
  const h2 = await page.locator('#head').getAttribute('transform');
  const ev = await page.evaluate((t0) => __face.events.filter((e) => e.pt > t0), t0);
  const blinks = ev.filter((e) => e.type === 'blink').length, sacc = ev.filter((e) => e.type === 'saccade').length;
  expect(blinks).toBeGreaterThanOrEqual(1);
  expect(sacc).toBeGreaterThanOrEqual(2);
  expect(h1).not.toBe(h2);
  results.idle = { seconds: 8, blinks, saccades: sacc };
});

test('thinking animation shows while waiting', async ({ page }) => {
  await open(page);
  await post(page, '/api/thinking', { on: true });
  await page.waitForTimeout(1200);
  const s = await page.evaluate(() => ({
    think: __face.state.thinkAmt, gy: __face.state.gaze.y,
    dots: [...document.querySelectorAll('.tdot')].map((d) => +d.getAttribute('opacity')),
  }));
  expect(s.think).toBeGreaterThan(.9);
  expect(s.gy).toBeLessThan(-4);                  // eyes drift up while thinking
  expect(Math.max(...s.dots)).toBeGreaterThan(.4);
  await page.screenshot({ path: path.join(OUT, 'thinking.png') });
  await post(page, '/api/thinking', { on: false });
  results.thinking = s;
});

test('lip-sync: mouth follows Piper phoneme timing and the audio envelope', async ({ page, request }) => {
  await open(page);
  const text = 'Maybe the moon will open its mouth tonight, and we will both be very quiet.';
  const msg = await post(page, '/api/speak', { text, mood: 'curious' });
  expect(msg.engine).toBe('piper');
  await page.waitForFunction((id) => __face.events.some((e) => e.type === 'speak-end' && e.id === id), msg.id, { timeout: 20000 });
  const { samples, events } = await page.evaluate((id) => ({ samples: __face.samples.filter((s) => s.id === id), events: __face.events.filter((e) => e.id === id) }), msg.id);
  const start = events.find((e) => e.type === 'speak-start'), end = events.find((e) => e.type === 'speak-end');
  expect(start.clock).toBe('audio');                                    // driven by the Web Audio clock
  const playedMs = end.pt - start.perfStart;
  expect(Math.abs(playedMs / 1000 - msg.duration)).toBeLessThan(0.15);  // played for the real audio length

  const wav = parseWav(Buffer.from(await (await request.get(msg.audio_url)).body()));
  const inside = samples.filter((s) => s.at >= 0 && s.at <= msg.duration);
  const times = inside.map((s) => s.at), openness = inside.map((s) => s.open);
  const env = times.map((t) => rmsAt(wav, t));
  const r0 = pearson(openness, env);
  const lag = bestLag(times, openness, (t) => rmsAt(wav, t));

  // closures: during each bilabial (m/b/p) cue the mouth closes
  const mbp = msg.cues.filter((c) => c.v === 'MBP' && c.dur >= 0.05);
  const closures = mbp.map((c) => {
    const win = inside.filter((s) => s.at >= c.t && s.at <= c.t + c.dur + 0.03);
    return Math.min(...win.map((s) => s.open));
  });
  const vowels = msg.cues.filter((c) => c.v === 'AI' && c.dur >= 0.07).map((c) => {
    const win = inside.filter((s) => s.at >= c.t && s.at <= c.t + c.dur + 0.03);
    return Math.max(...win.map((s) => s.open));
  });
  // fraction of frames whose rendered viseme equals the Piper cue at that instant (+25 ms anticipation)
  const cueAt = (t) => (msg.cues.find((c) => t >= c.t && t < c.t + c.dur) || { v: 'rest' }).v;
  const match = inside.filter((s) => s.vis === cueAt(s.at + 0.025)).length / inside.length;

  results.lipsync = { text, duration: msg.duration, frames: inside.length, fps: +(inside.length / msg.duration).toFixed(1),
    pearson_open_vs_rms: +r0.toFixed(3), best_lag_s: lag.lag, best_lag_r: +lag.r.toFixed(3),
    mbp_cues: mbp.length, mbp_min_open: closures.map((x) => +x.toFixed(3)), open_vowel_max_open: vowels.map((x) => +x.toFixed(3)),
    viseme_frame_match: +match.toFixed(3), played_ms: Math.round(playedMs) };
  console.log('lipsync', JSON.stringify(results.lipsync));

  expect(inside.length / msg.duration).toBeGreaterThan(20);   // animation keeps up
  expect(match).toBeGreaterThan(0.97);
  expect(r0).toBeGreaterThan(0.25);
  expect(lag.r).toBeGreaterThan(0.35);
  expect(Math.abs(lag.lag)).toBeLessThanOrEqual(0.08);        // mouth within 80 ms of the sound
  expect(mbp.length).toBeGreaterThanOrEqual(3);
  for (const c of closures) expect(c).toBeLessThan(0.15);
  for (const v of vowels) expect(v).toBeGreaterThan(0.45);
});

test('fully offline: no request leaves 127.0.0.1 during the demo', async ({ page }) => {
  const external = [];
  await page.route('**/*', (route) => {
    const u = new URL(route.request().url());
    if (u.hostname !== '127.0.0.1' && u.protocol !== 'data:') { external.push(u.href); return route.abort(); }
    return route.continue();
  });
  page.on('websocket', (ws) => { if (!ws.url().startsWith('ws://127.0.0.1')) external.push(ws.url()); });
  await open(page);
  await post(page, '/api/demo', { loop: false });
  await page.waitForFunction(() => __face.events.filter((e) => e.type === 'speak-end').length >= 2, null, { timeout: 30000 });
  await post(page, '/api/demo/stop', {});
  expect(external).toEqual([]);
  results.offline = { external_requests: external.length };
});

test('standalone fallback works with no server at all (file://)', async ({ page }) => {
  await page.goto('file://' + path.resolve('../web/index.html') + '?debug=1');
  await page.waitForFunction(() => __face.events.some((e) => e.type === 'standalone'));
  await page.waitForFunction(() => __face.events.some((e) => e.type === 'speak-start'), null, { timeout: 10000 });
  const clock = await page.evaluate(() => __face.events.find((e) => e.type === 'speak-start').clock);
  expect(clock).toBe('perf');      // silent, text-estimated timing
  results.standalone = { ok: true };
});

test('phone-sized viewport still shows the whole face and controls', async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 });
  const page = await ctx.newPage();
  await page.goto(test.info().project.use.baseURL + '/');
  await page.waitForTimeout(800);
  const box = await page.locator('#face').boundingBox();
  expect(box.width).toBeLessThanOrEqual(390);
  await expect(page.locator('#panel')).toBeVisible();
  await page.screenshot({ path: path.join(OUT, 'phone.png') });
  await ctx.close();
});
