// Shared helpers for tests and the demo recorder.
export function parseWav(buf) {
  const dv = new DataView(buf.buffer, buf.byteOffset, buf.byteLength);
  let off = 12, sr = 22050, data = null;
  while (off < buf.length - 8) {
    const id = buf.toString('ascii', off, off + 4), size = dv.getUint32(off + 4, true);
    if (id === 'fmt ') sr = dv.getUint32(off + 12, true);
    if (id === 'data') { data = new Int16Array(buf.buffer.slice(buf.byteOffset + off + 8, buf.byteOffset + off + 8 + size)); break; }
    off += 8 + size;
  }
  return { sr, pcm: data };
}

// RMS envelope sampled at arbitrary times (seconds), window 30 ms.
export function rmsAt({ sr, pcm }, t, win = 0.03) {
  const a = Math.max(0, Math.floor((t - win / 2) * sr)), b = Math.min(pcm.length, Math.floor((t + win / 2) * sr));
  if (b <= a) return 0;
  let s = 0; for (let i = a; i < b; i++) s += (pcm[i] / 32768) ** 2;
  return Math.sqrt(s / (b - a));
}

export function pearson(x, y) {
  const n = Math.min(x.length, y.length); if (n < 3) return 0;
  let mx = 0, my = 0; for (let i = 0; i < n; i++) { mx += x[i]; my += y[i]; } mx /= n; my /= n;
  let sxy = 0, sxx = 0, syy = 0;
  for (let i = 0; i < n; i++) { const dx = x[i] - mx, dy = y[i] - my; sxy += dx * dy; sxx += dx * dx; syy += dy * dy; }
  return sxy / Math.sqrt(sxx * syy || 1);
}

// Best lag (seconds) in [-maxLag, maxLag] maximizing corr(open(t), env(t + lag)).
export function bestLag(times, open, envFn, maxLag = 0.25, step = 0.01) {
  let best = { lag: 0, r: -2 };
  for (let lag = -maxLag; lag <= maxLag + 1e-9; lag += step) {
    const env = times.map((t) => envFn(t + lag));
    const r = pearson(open, env);
    if (r > best.r) best = { lag: +lag.toFixed(3), r };
  }
  return best;
}
