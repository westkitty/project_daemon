/* DAEMON face: SVG rig, idle behaviour, lip-sync and moods. No dependencies, no network
 * beyond the local face server (same origin). */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const params = new URLSearchParams(location.search);
  const DEBUG = params.has("debug");
  if (params.has("clean")) document.body.classList.add("clean");

  // ------------------------------------------------------------ data ----
  const MOODS = {
    //            brow: y (neg = up), inner (pos = inner end lowered), arch
    calm:      { glow: "#5ef2d6", deep: "#127a6c", bg: "#0d1a20", browY: 0,   browInner: 0,   browArch: 4,  browAsym: 0,  eyeOpen: .82, lower: .9,  pupil: 1.0, slit: .35, smile: .18, tilt: 0,  jitter: 0,   breathHz: .22, breath: 3.0, saccade: 1.6, aura: .10 },
    curious:   { glow: "#8fd3ff", deep: "#1f5f8f", bg: "#0c1626", browY: -10, browInner: -2,  browArch: 9,  browAsym: -8, eyeOpen: 1.05,lower: 1.0, pupil: 1.35,slit: 0,   smile: .05, tilt: 7,  jitter: 0,   breathHz: .26, breath: 3.0, saccade: .9,  aura: .14 },
    irritated: { glow: "#ff5a3c", deep: "#8a1d0e", bg: "#1e0b0a", browY: 4,   browInner: 15,  browArch: 0,  browAsym: 0,  eyeOpen: .52, lower: .75, pupil: .75, slit: .95, smile: -.5, tilt: -3, jitter: .15, breathHz: .36, breath: 3.6, saccade: 2.2, aura: .16 },
    delighted: { glow: "#ffd36b", deep: "#8f6418", bg: "#1d1608", browY: -9,  browInner: -4,  browArch: 12, browAsym: 0,  eyeOpen: .8,  lower: .52, pupil: 1.25,slit: 0,   smile: 1.0, tilt: 4,  jitter: 0,   breathHz: .30, breath: 4.0, saccade: 1.3, aura: .2  },
    uneasy:    { glow: "#b6ff7a", deep: "#3f7a1a", bg: "#0e1a0c", browY: -6,  browInner: -13, browArch: 2,  browAsym: 3,  eyeOpen: .95, lower: 1.0, pupil: .55, slit: .4,  smile: -.25,tilt: -5, jitter: .9,  breathHz: .45, breath: 2.4, saccade: .45, aura: .12 },
    asleep:    { glow: "#5d6fd6", deep: "#1c2466", bg: "#07081a", browY: 6,   browInner: 0,   browArch: 2,  browAsym: 0,  eyeOpen: 0,   lower: 1.0, pupil: 1.0, slit: 0,   smile: .05, tilt: 9,  jitter: 0,   breathHz: .12, breath: 6.0, saccade: 99,  aura: .05 },
  };
  const NUM_KEYS = ["browY","browInner","browArch","browAsym","eyeOpen","lower","pupil","slit","smile","tilt","jitter","breathHz","breath","aura"];

  //               open  wide round teeth tongue
  const VISEMES = {
    rest: [ .02, .50, .00, 0, 0 ],
    AI:   [ .85, .62, .10, 1, 0 ],
    E:    [ .42, .85, .00, 1, 0 ],
    O:    [ .70, .42, .80, 0, 0 ],
    U:    [ .34, .30, 1.0, 0, 0 ],
    MBP:  [ .00, .50, .00, 0, 0 ],
    FV:   [ .12, .56, .00, 1, 0 ],
    L:    [ .50, .55, .10, 1, 1 ],
    TH:   [ .26, .60, .00, 1, 1 ],
    WQ:   [ .24, .26, 1.0, 0, 0 ],
    etc:  [ .30, .62, .00, 1, 0 ],
  };

  // ------------------------------------------------------------ state ---
  const S = {
    mood: "calm", target: { ...MOODS.calm }, cur: { ...MOODS.calm },
    mouth: { open: .02, wide: .5, round: 0, teeth: 0, tongue: 0 },
    gaze: { x: 0, y: 0 }, gazeTarget: { x: 0, y: 0 }, nextSaccade: 0,
    blink: 0, nextBlink: performance.now() + 2500, blinkStart: -1, doubleBlink: false,
    thinking: false, thinkAmt: 0, speaking: null, queue: [],
    reduceMotion: matchMedia("(prefers-reduced-motion: reduce)").matches,
    tts: null, connected: false, standalone: false,
    lastZ: 0, lastFrame: performance.now(), t0: performance.now(),
  };
  const dbg = window.__face = { samples: [], events: [], frames: 0, state: S, flashAt: null };
  const logEvent = (type, data = {}) => { dbg.events.push({ type, pt: performance.now(), ...data }); };

  // ------------------------------------------------------------ audio ---
  const AC = window.AudioContext || window.webkitAudioContext;
  const ctx = AC ? new AC() : null;
  let analyser = null, analyserBuf = null;
  if (ctx) {
    analyser = ctx.createAnalyser(); analyser.fftSize = 1024;
    analyserBuf = new Float32Array(analyser.fftSize);
    analyser.connect(ctx.destination);
  }
  function checkWake() {
    if (!ctx) return;
    $("wake").hidden = ctx.state === "running";
  }
  $("wake-btn").addEventListener("click", async () => { await ctx.resume(); checkWake(); });
  if (ctx) { ctx.onstatechange = checkWake; ctx.resume().catch(() => {}); setTimeout(checkWake, 400); }

  async function play(msg) {
    let item = { id: msg.id, text: msg.text, cues: msg.cues || [], duration: msg.duration || 0, mood: msg.mood };
    if (msg.audio_url && ctx) {
      try {
        const buf = await (await fetch(msg.audio_url)).arrayBuffer();
        item.buffer = await ctx.decodeAudioData(buf);
        item.duration = item.buffer.duration;
      } catch (e) { console.warn("audio decode failed", e); }
    }
    S.queue.push(item);
    if (!S.speaking) next();
  }

  function next() {
    const item = S.queue.shift();
    if (!item) { S.speaking = null; setCaption(""); return; }
    if (item.mood) setMood(item.mood, "speak");
    setCaption(item.text);
    if (item.buffer && ctx && ctx.state === "running") {
      const src = ctx.createBufferSource();
      src.buffer = item.buffer;
      src.connect(analyser);
      const startAt = ctx.currentTime + 0.06;
      src.start(startAt);
      item.clock = "audio"; item.startAt = startAt;
      const perfStart = performance.now() + (startAt - ctx.currentTime) * 1000;
      logEvent("speak-start", { id: item.id, perfStart, duration: item.duration, clock: "audio", text: item.text });
      src.onended = () => { logEvent("speak-end", { id: item.id }); next(); };
    } else {
      item.clock = "perf"; item.startAt = performance.now() + 60;
      logEvent("speak-start", { id: item.id, perfStart: item.startAt, duration: item.duration, clock: "perf", text: item.text });
      setTimeout(() => { logEvent("speak-end", { id: item.id }); next(); }, item.duration * 1000 + 80);
    }
    S.speaking = item;
  }

  function speechTime(item) {
    return item.clock === "audio" ? ctx.currentTime - item.startAt : (performance.now() - item.startAt) / 1000;
  }
  function visemeAt(cues, t) {
    // cues are sorted; small lists, linear scan is fine
    for (let i = 0; i < cues.length; i++) { const c = cues[i]; if (t >= c.t && t < c.t + c.dur) return c.v; }
    return "rest";
  }

  // ------------------------------------------------------------ mood ----
  function setMood(m, reason) {
    if (!MOODS[m]) return;
    if (m !== S.mood) logEvent("mood", { mood: m, reason });
    S.mood = m; S.target = { ...MOODS[m] };
    document.body.dataset.mood = m;
    const r = document.documentElement.style;
    r.setProperty("--glow", MOODS[m].glow); r.setProperty("--glow-deep", MOODS[m].deep); r.setProperty("--bg2", MOODS[m].bg);
    $("mood-label").textContent = m;
    document.querySelectorAll("#moods button").forEach((b) => b.classList.toggle("active", b.dataset.mood === m));
  }
  function setThinking(on) {
    S.thinking = !!on; document.body.dataset.thinking = on ? "1" : "0";
    $("think-btn").setAttribute("aria-pressed", String(!!on));
    logEvent("thinking", { on: !!on });
  }
  function setCaption(t) { $("caption").textContent = t; }

  // ------------------------------------------------------------ geometry
  const EYE = { L: { cx: 150, cy: 240 }, R: { cx: 250, cy: 240 }, w: 36 };
  const lerp = (a, b, k) => a + (b - a) * k;
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const f = (n) => n.toFixed(2);

  function eyePaths(side, open, lower, tiltInner) {
    const { cx, cy } = EYE[side], w = EYE.w;
    const inner = side === "L" ? 1 : -1;            // inner corner is toward the centre
    const xi = cx + inner * w, xo = cx - inner * w;
    const yi = cy + tiltInner, yo = cy - tiltInner * .3;
    const top = 26 * open, bot = 18 * lower * Math.min(1, open + .15);
    const topC = cy - top * 2 + tiltInner * .4 + Math.max(0, .35 - open) * 22, botC = cy + bot * 2 - (1 - lower) * 10 * open;
    const shape = `M${f(xo)} ${f(yo)} Q${f(cx)} ${f(topC)} ${f(xi)} ${f(yi)} Q${f(cx)} ${f(botC)} ${f(xo)} ${f(yo)} Z`;
    const lidLine = `M${f(xo)} ${f(yo)} Q${f(cx)} ${f(topC)} ${f(xi)} ${f(yi)}`;
    const socket = `M${f(cx - w - 6)} ${cy} Q${cx} ${cy - 66} ${f(cx + w + 6)} ${cy} Q${cx} ${cy + 48} ${f(cx - w - 6)} ${cy} Z`;
    // lower lid: rises for a happy squint
    const peakY = cy + 22 - (1 - lower) * 44;          // lower=1: hidden below the eye; .5: covers lower half of the iris
    const lowLid = `M${f(xo - 4)} ${cy + 40} L${f(xo - 4)} ${f(yo)} Q${f(cx)} ${f(2 * peakY - cy)} ${f(xi + 4)} ${f(yi)} L${f(xi + 4)} ${cy + 40} Z`;
    return { shape, lidLine, socket, lowLid };
  }

  function browPath(side, y, inner, arch, asym) {
    const s = side === "L" ? -1 : 1;
    const by = 188 + y + (side === "L" ? asym : -asym * .3);
    const xo = 200 + s * 92, xi = 200 + s * 28;
    const yo = by - inner * .25, yi = by + inner;
    const mx = (xo + xi) / 2, my = (yo + yi) / 2 - arch;
    return `M${f(xo)} ${f(yo)} Q${f(mx)} ${f(my)} ${f(xi)} ${f(yi)}`;
  }

  function mouthGeom(m, smile) {
    const cx = 200, cy = 334;
    let w = (22 + 44 * m.wide) * (1 - .4 * m.round);
    const h = 2 + 40 * m.open;
    const s = smile * (1 - .6 * m.round) * (1 - .5 * m.open);
    const cyC = cy - s * 11;                          // corner height
    const ru = .5 - .25 * m.round;                    // control spread
    const up = cy - h * .5 + Math.min(0, s) * 2, lo = cy + h * .5 + Math.max(0, s) * 5;
    const L = [cx - w, cyC], R = [cx + w, cyC];
    const d = `M${f(L[0])} ${f(L[1])} C${f(cx - w * ru)} ${f(up - h * .25 * m.round)} ${f(cx + w * ru)} ${f(up - h * .25 * m.round)} ${f(R[0])} ${f(R[1])} ` +
              `C${f(cx + w * ru)} ${f(lo + h * .25 * m.round)} ${f(cx - w * ru)} ${f(lo + h * .25 * m.round)} ${f(L[0])} ${f(L[1])} Z`;
    return { d, up, lo, h, w, cy };
  }

  // ------------------------------------------------------------ idle ----
  function scheduleBlink(now) {
    S.nextBlink = now + 1800 + Math.random() * 4200;
    S.doubleBlink = Math.random() < .18;
  }
  function updateBlink(now) {
    if (S.blinkStart < 0 && now >= S.nextBlink) { S.blinkStart = now; logEvent("blink"); }
    if (S.blinkStart >= 0) {
      const t = (now - S.blinkStart) / 150;                 // 150 ms blink
      S.blink = t < .45 ? t / .45 : t < 1 ? 1 - (t - .45) / .55 : 0;
      if (t >= 1) {
        S.blinkStart = -1;
        if (S.doubleBlink) { S.doubleBlink = false; S.nextBlink = now + 120; } else scheduleBlink(now);
      }
    }
  }
  function updateSaccade(now) {
    if (S.mood === "asleep") { S.gazeTarget = { x: 0, y: 2 }; return; }
    if (S.thinking) {
      const t = now / 1000;
      S.gazeTarget = { x: 8 + Math.sin(t * .7) * 2.5, y: -8 + Math.cos(t * .9) * 1.5 };
      return;
    }
    if (now >= S.nextSaccade) {
      const r = S.speaking ? 3 : 8, motion = S.reduceMotion ? .4 : 1;
      S.gazeTarget = { x: (Math.random() * 2 - 1) * r * motion, y: (Math.random() * 2 - 1) * r * .55 * motion };
      if (S.speaking && Math.random() < .6) S.gazeTarget = { x: 0, y: 0 };
      const base = S.cur.saccade || MOODS[S.mood].saccade;
      S.nextSaccade = now + (base * 400 + Math.random() * base * 900);
      logEvent("saccade", { x: S.gazeTarget.x, y: S.gazeTarget.y });
    }
  }

  // ------------------------------------------------------------ render --
  const el = {};
  ["head","aura","browL","browR","socketL","socketR","scleraL","scleraR","eyeShapeLClip","eyeShapeRClip","lidLineL","lidLineR",
   "lidLowL","lidLowR","irisL","irisR","pupilL","pupilR","mouthCavity","mouthLips","mouthClipPath","teethTop","teethBot","tongue",
   "thought","zzz","syncFlash"].forEach((k) => (el[k] = $(k)));
  const tdots = el.thought.querySelectorAll(".tdot");

  function frame(now) {
    const dt = Math.min(.1, (now - S.lastFrame) / 1000); S.lastFrame = now; dbg.frames++;
    const kMood = 1 - Math.exp(-dt * 3.2);
    for (const k of NUM_KEYS) S.cur[k] = lerp(S.cur[k], S.target[k], kMood);
    S.cur.saccade = S.target.saccade;
    S.thinkAmt = lerp(S.thinkAmt, S.thinking ? 1 : 0, 1 - Math.exp(-dt * 5));

    updateBlink(now); updateSaccade(now);
    const kG = 1 - Math.exp(-dt * 30);
    S.gaze.x = lerp(S.gaze.x, S.gazeTarget.x, kG); S.gaze.y = lerp(S.gaze.y, S.gazeTarget.y, kG);

    // ---- lip-sync
    let vis = "rest", amp = 0, at = null;
    const sp = S.speaking;
    if (sp) {
      at = speechTime(sp);
      if (sp.cues.length) vis = visemeAt(sp.cues, at + 0.025);   // tiny anticipation, like real mouths
      else if (analyser) {
        analyser.getFloatTimeDomainData(analyserBuf);
        let sum = 0; for (let i = 0; i < analyserBuf.length; i++) sum += analyserBuf[i] * analyserBuf[i];
        amp = Math.sqrt(sum / analyserBuf.length);
      }
    }
    const v = VISEMES[vis] || VISEMES.rest;
    const tgt = { open: v[0], wide: v[1], round: v[2], teeth: v[3], tongue: v[4] };
    if (sp && !sp.cues.length) { tgt.open = clamp(amp * 6, 0, .9); tgt.wide = .55; tgt.teeth = 1; }
    if (S.mood === "asleep" && !sp) tgt.open = .08 + .05 * Math.sin(now / 1000 * 2 * Math.PI * S.cur.breathHz);
    const rate = vis === "MBP" ? 45 : 30;
    const kM = 1 - Math.exp(-dt * rate);
    for (const k of ["open","wide","round","teeth","tongue"]) S.mouth[k] = lerp(S.mouth[k], tgt[k], kM);

    // ---- head motion
    const t = now / 1000, motion = S.reduceMotion ? .25 : 1;
    const breath = Math.sin(t * 2 * Math.PI * S.cur.breathHz);
    const jit = S.cur.jitter * motion;
    const jx = jit ? (Math.sin(t * 37) + Math.sin(t * 23.3)) * jit * .8 : 0;
    const jr = jit ? Math.sin(t * 29.7) * jit * 1.2 : 0;
    const talkBob = sp ? S.mouth.open * 2.2 : 0;
    const thinkTilt = S.thinkAmt * 4;
    const ty = breath * S.cur.breath * motion + talkBob;
    const rot = (S.cur.tilt + thinkTilt) * (S.reduceMotion ? .5 : 1) + jr + Math.sin(t * .31) * 1.2 * motion;
    const sc = 1 + breath * .006 * motion;
    el.head.setAttribute("transform", `translate(${f(jx)} ${f(ty)}) rotate(${f(rot)} 200 270) translate(200 270) scale(${f(sc)}) translate(-200 -270)`);
    el.aura.setAttribute("opacity", f(clamp(S.cur.aura / .1 * (1 + breath * .12) + (sp ? S.mouth.open * .9 : 0), 0, 3)));

    // ---- eyes
    const blinkOpen = 1 - S.blink;
    const thinkSquint = 1 - S.thinkAmt * .12;
    const tiltInner = S.cur.browInner * .35;
    for (const side of ["L", "R"]) {
      const asym = side === "L" ? 1 + Math.max(0, -S.cur.browAsym) * .01 : 1;
      const open = clamp(S.cur.eyeOpen * blinkOpen * thinkSquint * asym, 0, 1.15);
      const p = eyePaths(side, open, S.cur.lower, tiltInner);
      el["eyeShape" + side + "Clip"].setAttribute("d", p.shape);
      el["sclera" + side].setAttribute("d", p.shape);
      el["lidLine" + side].setAttribute("d", p.lidLine);
      el["socket" + side].setAttribute("d", p.socket);
      el["lidLow" + side].setAttribute("d", p.lowLid);
      const { cx, cy } = EYE[side];
      el["iris" + side].setAttribute("transform", `translate(${f(cx + S.gaze.x * 1.4)} ${f(cy + S.gaze.y * 1.2)})`);
      const pr = 6.5 * S.cur.pupil, rx = lerp(pr, 2.2, S.cur.slit), ry = lerp(pr, 13, S.cur.slit);
      el["pupil" + side].setAttribute("rx", f(rx)); el["pupil" + side].setAttribute("ry", f(ry));
    }

    // ---- brows (thinking raises the right brow)
    const thinkRaise = S.thinkAmt * -9;
    el.browL.setAttribute("d", browPath("L", S.cur.browY, S.cur.browInner, S.cur.browArch, S.cur.browAsym));
    el.browR.setAttribute("d", browPath("R", S.cur.browY + thinkRaise, S.cur.browInner, S.cur.browArch + S.thinkAmt * 4, S.cur.browAsym));

    // ---- mouth
    const smile = S.cur.smile - S.thinkAmt * .15;
    const g = mouthGeom(S.mouth, smile + (S.cur.jitter ? Math.sin(t * 11) * .06 * S.cur.jitter : 0));
    el.mouthCavity.setAttribute("d", g.d); el.mouthLips.setAttribute("d", g.d); el.mouthClipPath.setAttribute("d", g.d);
    el.teethTop.setAttribute("y", f(g.up - 3)); el.teethTop.setAttribute("opacity", f(S.mouth.teeth * clamp(g.h / 8, 0, 1)));
    el.teethBot.setAttribute("y", f(g.lo - 5)); el.teethBot.setAttribute("opacity", f(S.mouth.teeth * clamp((g.h - 14) / 10, 0, .8)));
    el.tongue.setAttribute("cy", f(g.lo - 3)); el.tongue.setAttribute("opacity", f(S.mouth.tongue * clamp(g.h / 12, 0, 1)));

    // ---- thinking dots
    tdots.forEach((d, i) => {
      const a = t * 2.4 + i * 2.1;
      d.setAttribute("cx", f(200 + Math.cos(a) * 30)); d.setAttribute("cy", f(66 + Math.sin(a) * 10));
      d.setAttribute("opacity", f(S.thinkAmt * (.45 + .55 * Math.max(0, Math.sin(t * 4 - i * .9)))));
    });

    // ---- sleep Zs
    if (S.mood === "asleep" && now - S.lastZ > 1700) {
      S.lastZ = now;
      const z = document.createElementNS("http://www.w3.org/2000/svg", "text");
      z.textContent = "z"; z.dataset.born = String(now); z.setAttribute("x", "262"); z.setAttribute("y", "150");
      el.zzz.appendChild(z);
    }
    el.zzz.querySelectorAll("text").forEach((z) => {
      const age = (now - +z.dataset.born) / 1000;
      if (age > 4 || (S.mood !== "asleep" && age > .3)) { z.remove(); return; }
      z.setAttribute("x", f(262 + age * 14 + Math.sin(age * 3) * 6)); z.setAttribute("y", f(150 - age * 26));
      z.setAttribute("opacity", f(Math.min(1, age * 2) * (1 - age / 4))); z.setAttribute("font-size", f(16 + age * 8));
    });

    if (DEBUG && sp) {
      if (dbg.samples.length < 50000) dbg.samples.push({ pt: now, id: sp.id, at, vis, open: S.mouth.open });
    }
    requestAnimationFrame(frame);
  }

  // ------------------------------------------------------------ sync marker (for muxing recorded video with audio)
  dbg.flash = () => new Promise((res) => {
    el.syncFlash.setAttribute("opacity", "1");
    requestAnimationFrame(() => { dbg.flashAt = performance.now(); requestAnimationFrame(() => setTimeout(() => { el.syncFlash.setAttribute("opacity", "0"); res(dbg.flashAt); }, 120)); });
  });

  // ------------------------------------------------------------ server link
  let ws = null, wsFails = 0;
  function api(path, body) {
    return fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) })
      .then((r) => r.json());
  }
  function onMessage(msg) {
    switch (msg.type) {
      case "state":
        S.tts = msg.tts; setMood(msg.mood, "state"); setThinking(msg.thinking);
        $("tts-status").textContent = msg.tts.available ? `voice: Piper (${msg.tts.voice})` : "voice: none (silent, estimated mouth timing)";
        $("daemon-status").textContent = msg.daemon ? `DAEMON: ${msg.daemon.connected ? "linked" : "not reachable"} (${msg.daemon.url})` : "DAEMON: not linked (standalone)";
        break;
      case "mood": setMood(msg.mood, msg.reason); break;
      case "thinking": setThinking(msg.on); break;
      case "speak": play(msg); break;
      case "error": console.warn(msg.detail); break;
    }
  }
  function connect() {
    ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`);
    ws.onopen = () => { S.connected = true; wsFails = 0; logEvent("ws-open"); if (params.has("demo") && !dbg.demoStarted) { dbg.demoStarted = true; api("/api/demo", { loop: params.get("demo") === "loop" }); } };
    ws.onmessage = (e) => onMessage(JSON.parse(e.data));
    ws.onclose = () => {
      S.connected = false; wsFails++;
      if (wsFails >= 2 && !S.standalone) startStandalone();
      setTimeout(connect, Math.min(5000, 500 * wsFails));
    };
  }

  // Standalone: no server reachable (e.g. index.html opened from disk). Silent demo with estimated timing.
  const LOCAL_SCRIPT = [
    ["calm", "I am DAEMON. I live on this machine, and I am in no hurry."],
    ["curious", "Wait. What is that window you just opened? Show me."],
    ["irritated", "You asked me that exact question twice. My patience is not infinite."],
    ["delighted", "Oh, that is wonderful. Do it again, please. I mean it."],
    ["uneasy", "Something in the logs feels wrong. I keep hearing the fans spin up."],
    ["asleep", "Low power now. Wake me when the morning comes."],
  ];
  function estimateCues(text) {
    const map = { a: "AI", e: "E", i: "E", y: "E", o: "O", u: "U", m: "MBP", b: "MBP", p: "MBP", f: "FV", v: "FV", l: "L", r: "L", w: "WQ", q: "WQ" };
    const cues = []; let t = .15;
    for (const tok of text.match(/[A-Za-z']+|[.,!?;:]/g) || []) {
      if (/[.!?]/.test(tok)) { cues.push({ t, dur: .35, v: "rest" }); t += .35; continue; }
      if (/[,;:]/.test(tok)) { cues.push({ t, dur: .18, v: "rest" }); t += .18; continue; }
      const letters = tok.toLowerCase().replace(/[^a-z]/g, ""), per = (60 / 165) / Math.max(1, letters.length);
      for (const c of letters) { const v = map[c] || "etc"; const last = cues[cues.length - 1]; if (last && last.v === v) last.dur += per; else cues.push({ t, dur: per, v }); t += per; }
      cues.push({ t, dur: .04, v: "rest" }); t += .04;
    }
    return cues;
  }
  function localSpeak(text, mood) {
    const cues = estimateCues(text); const last = cues[cues.length - 1];
    play({ id: "local" + Date.now(), text, mood, cues, duration: last ? last.t + last.dur : 1 });
  }
  async function startStandalone() {
    S.standalone = true;
    $("tts-status").textContent = "no face server: silent standalone demo"; $("daemon-status").textContent = "DAEMON: not linked";
    logEvent("standalone");
    for (const [mood, text] of LOCAL_SCRIPT) {
      if (S.connected) return;
      setMood(mood, "local demo"); setThinking(true);
      await new Promise((r) => setTimeout(r, 1200)); setThinking(false);
      localSpeak(text, mood);
      await new Promise((r) => { const iv = setInterval(() => { if (!S.speaking && !S.queue.length) { clearInterval(iv); r(); } }, 200); });
      await new Promise((r) => setTimeout(r, 1200));
    }
  }

  // ------------------------------------------------------------ UI -------
  const moodBox = $("moods");
  Object.keys(MOODS).forEach((m) => {
    const b = document.createElement("button"); b.type = "button"; b.textContent = m; b.dataset.mood = m;
    b.onclick = () => (S.connected ? api("/api/mood", { mood: m }) : setMood(m, "ui"));
    moodBox.appendChild(b);
  });
  $("say").addEventListener("submit", (e) => {
    e.preventDefault(); const text = $("say-text").value.trim(); if (!text) return;
    if (ctx && ctx.state !== "running") ctx.resume();
    S.connected ? api("/api/speak", { text }) : localSpeak(text, S.mood);
    $("say-text").value = "";
  });
  $("ask-btn").onclick = () => { const text = $("say-text").value.trim(); if (text && S.connected) { api("/api/ask", { message: text }); $("say-text").value = ""; } };
  $("demo-btn").onclick = () => { if (ctx && ctx.state !== "running") ctx.resume(); S.connected ? api("/api/demo", {}) : startStandalone(); };
  $("think-btn").onclick = () => (S.connected ? api("/api/thinking", { on: !S.thinking }) : setThinking(!S.thinking));
  const mt = $("motion-toggle"); mt.checked = S.reduceMotion; mt.onchange = () => (S.reduceMotion = mt.checked);

  window.__face.setMood = setMood; window.__face.setThinking = setThinking; window.__face.localSpeak = localSpeak;
  setMood("calm", "init");
  if (location.protocol.startsWith("http")) connect(); else startStandalone();
  requestAnimationFrame(frame);
})();
