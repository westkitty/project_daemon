# DAEMON Face

DAEMON Face is an animated, expressive face for DAEMON that runs in the browser. It speaks with an offline neural voice (Piper) and moves its mouth from Piper's own phoneme timing. It also blinks, glances around, breathes, shows a thinking animation while it waits, and changes between six moods based on DAEMON's live state.

Everything runs on your machine. The face server listens on `127.0.0.1` only and makes no cloud speech or AI calls. The page loads no fonts, CDNs or other outside assets.

![moods](docs/moods.png)

| | |
|---|---|
| Voice | Piper `en_US-lessac-medium` (ONNX, CPU, 63 MB) |
| Mouth timing | Piper phoneme alignments: exact audio-sample counts per phoneme, mapped to 11 mouth shapes |
| Fallback | No Piper or no voice file: silent speech with text-estimated timing (labelled in the UI). No server at all (`index.html` opened from disk): a silent standalone demo |
| Moods | calm, curious, irritated, delighted, uneasy, asleep, plus the "thinking" overlay |
| DAEMON link | Reads DAEMON's existing `GET /status`, `WS /ws` (`fx_trigger`) and `POST /say`. No changes to DAEMON are needed |

> **Untested on a real Mac.** This was built and tested on a Linux x86 box (headless Chromium). Performance and audio playback on an M1 MacBook Air with 8 GB are **untested**. The figures below are Linux measurements and estimates, not Mac results.

---

## Run it on an M1 MacBook Air (8 GB)

Each step is one command. Run them from Terminal in order. The paths assume DAEMON lives where `server/config.py` says it does (`~/Desktop/Anti_grav/project_daemon`). Change the `cd` if yours is somewhere else.

**1. Get the branch**
```bash
cd ~/Desktop/Anti_grav/project_daemon && git fetch origin && git checkout feature/daemon-face
```

**2. Install Python 3.12, if you don't have 3.11 or newer** (current `onnxruntime` wheels for Apple Silicon need Python 3.11+)
```bash
brew install python@3.12
```

**3. Create a virtual environment for the face**
```bash
cd ~/Desktop/Anti_grav/project_daemon/face && python3.12 -m venv .venv
```

**4. Install dependencies** (about 275 MB on disk, measured on Linux: FastAPI, uvicorn, Piper and onnxruntime)
```bash
cd ~/Desktop/Anti_grav/project_daemon/face && .venv/bin/pip install -r requirements.txt
```

**5. Download the voice once** (about 63 MB). After this, nothing needs the internet.
```bash
cd ~/Desktop/Anti_grav/project_daemon/face && .venv/bin/python -m piper.download_voices --download-dir voices en_US-lessac-medium
```

**6. Start the face**
```bash
cd ~/Desktop/Anti_grav/project_daemon/face && .venv/bin/python -m daemon_face
```

**7. Open it and watch the scripted demo** (in a second Terminal tab. Click "Wake DAEMON" once if Safari or Chrome blocks sound.)
```bash
open "http://127.0.0.1:8777/?demo=1"
```

**8. Follow a running DAEMON instead** (start DAEMON's own server first, on port 8666)
```bash
cd ~/Desktop/Anti_grav/project_daemon/face && .venv/bin/python -m daemon_face --daemon-url http://127.0.0.1:8666
```

**9. Make it say something from any script**
```bash
curl -s -X POST http://127.0.0.1:8777/api/speak -H 'Content-Type: application/json' -d '{"text":"I noticed you came back.","mood":"curious"}'
```

**10. Run the Python tests (optional)**
```bash
cd ~/Desktop/Anti_grav/project_daemon/face && .venv/bin/pip install -r requirements-dev.txt && .venv/bin/python -m pytest -q tests
```

**11. Run the Playwright browser tests (optional)** (downloads Chromium once, about 150 MB)
```bash
cd ~/Desktop/Anti_grav/project_daemon/face/e2e && npm install && npx playwright install chromium && PYTHON=../.venv/bin/python npx playwright test
```

**12. Re-record the demo clip with sound (optional)** (needs `brew install ffmpeg` and the face from step 6 running)
```bash
cd ~/Desktop/Anti_grav/project_daemon/face/e2e && node record-demo.mjs ../demo-out
```

Useful flags: `--port 8777`, `--voice path/to/voice.onnx`, `--length-scale 1.15` (slower, more deliberate speech), `--sleep-window 2-8` or `off`, `--demo` (loops the demo for every viewer), and `--allow-lan-daemon` (lets a DAEMON on another Mac on your LAN in, never a public address). Page options: `?clean=1` hides the control panel, `?demo=1` runs the demo once, `?demo=loop` loops it, `?debug=1` logs timing for tests.

### Expected resource use (measured on Linux, Mac untested)
- Piper synthesis took about 0.025 s per second of speech (real-time factor 0.024) on a Xeon box. The M1 is a different CPU, so expect a different number. The original rhasspy/piper README describes it as "optimized for the Raspberry Pi 4", so an M1 should have plenty of headroom (**untested**).
- The face server's peak memory was about 320 MB RSS with the voice loaded. Next to DAEMON and an Ollama model on an 8 GB Air, that should fit. The biggest memory user will be the Ollama model, not the face.
- The browser side is one SVG updated at 60 fps with no WebGL. Headless Chromium kept 60 fps during speech.

---

## How it fits DAEMON

DAEMON already exposes everything the face needs (see `server/api/routes.py`, `server/api/websocket.py` and `server/daemon_core/*`):

| DAEMON source | What the face does |
|---|---|
| `GET /status` → `state`, `stats{patience,autonomy,intimacy,chaos}`, `last_interaction` | Polled every 3 s and turned into a mood (rules below) |
| `WS /ws?device_name=daemon-face` → `{"type":"fx_trigger","fx":{"type":"glitch"\|"glow"\|"shake"}}` | Flashes the matching mood for 6 s |
| `POST /say` → `{response, daemon_state, stats}` | `POST /api/ask` (or the "Ask DAEMON" button) forwards your message, speaks DAEMON's reply aloud, and sets the mood from the returned stats |
| `config.SLEEP_WINDOW = (2, 8)` | Inside that window DAEMON shows as asleep (`--sleep-window`) |

Mood rules (`daemon_face/moods.py`). The first rule that matches wins. The thresholds reuse DAEMON's own from `fx.py` and `drift.py`:

1. `state` is itself a mood word (for example `"asleep"` or `"sleeping"`): use it
2. Inside the sleep window: **asleep**
3. fx `shake`, or patience < 0.2: **irritated**
4. fx `glitch`, chaos > 0.7, or loneliness > 0.5 (DAEMON's own formula, which counts days since the last interaction): **uneasy**
5. fx `glow`, or intimacy > 0.7: **delighted**
6. Last interaction under 2 minutes ago: **curious**
7. Otherwise: **calm**

The face uses DAEMON's existing endpoints read-only, with one exception: `/api/ask` calls `/say`, which is DAEMON's normal conversation path. By default the adapter only talks to a loopback DAEMON URL and refuses anything else. `--allow-lan-daemon` also accepts private LAN addresses, for the "Big Mac" deployment, but never public ones.

> Note: DAEMON's own `server/config.py` binds to `0.0.0.0` (LAN). This branch leaves DAEMON's server untouched. Only the face is localhost-only.

---

## Local API (127.0.0.1 only)

Base URL: `http://127.0.0.1:8777`. Interactive docs are at `/api/docs`.

| Method and path | Body | Effect |
|---|---|---|
| `POST /api/speak` | `{"text": "...", "mood": "curious"}`, or `{"text": "...", "state": "idle", "stats": {...}}` | Synthesizes with Piper, pushes audio and mouth cues to every open face, and returns them |
| `POST /api/mood` | `{"mood": "irritated"}`, or a DAEMON-style `{"state", "stats", "last_interaction"}` | Sets the mood (DAEMON payloads go through the mood rules) |
| `POST /api/thinking` | `{"on": true}` | Thinking animation (dots orbit, eyes drift up, one brow lifts). Turns off automatically when speech starts |
| `POST /api/ask` | `{"message": "..."}` | Needs `--daemon-url`. Sends the message to DAEMON's `/say` and speaks the reply |
| `POST /api/demo` and `POST /api/demo/stop` | `{"loop": false}` | Scripted demo, one line per mood |
| `GET /api/state` and `GET /api/health` | | Current mood, TTS status and DAEMON link status |
| `GET /api/audio/{id}.wav` | | The last 32 utterances, kept in memory only |
| `WS /ws` | send `{"type":"speak","text":...}`, `{"type":"mood","mood":...}` or `{"type":"thinking","on":true}` | Receives `state`, `mood`, `thinking` and `speak` messages |

A `speak` message looks like `{"id","text","mood","audio_url","duration","engine","cues":[{"t":0.07,"dur":0.06,"v":"MBP","ph":"m"}, ...]}`. The cue times are seconds from the start of the WAV.

Safety: the server refuses to start on any non-loopback `--host`. It also rejects any request whose `Host` header isn't `127.0.0.1`, `localhost` or `::1` (a DNS-rebinding guard), and any cross-origin POST or WebSocket, so other web pages can't drive it.

---

## How the lip-sync works

1. **Phoneme timing from the voice itself.** Piper 1.8 can patch the voice model in memory so that it returns, for every phoneme, the number of audio samples it occupies (`PiperVoice.load(..., include_alignments=True)`). These counts add up exactly to the length of the audio, so the timeline is exact rather than estimated.
2. **Phonemes to mouth shapes.** IPA symbols map to 11 visemes: rest, AI, E, O, U, MBP, FV, L, TH, WQ and etc. This is the classic Preston Blair grouping that most 2D lip-sync tools use. Stress and length marks merge into the next sound. Cues under 35 ms fold into their neighbour, except lip closures (m/b/p).
3. **Played on the audio clock.** The browser plays the WAV through Web Audio and looks up the mouth shape at `audioContext.currentTime − startTime` every frame, with 25 ms of anticipation because real mouths move slightly before the sound. That means the mouth follows the sound the listener actually hears, not a timer that can drift.
4. **Smoothing.** Mouth parameters (open, wide, round, teeth, tongue) ease toward each target with a time constant of about 33 ms (22 ms for closures), which gives natural co-articulation.
5. **Fallback.** With audio but no cues, the mouth follows the amplitude envelope (AnalyserNode RMS). With no audio, it uses letter-based timing.

## Why Piper (and not Kokoro) on an 8 GB M1

| | Piper (`en_US-lessac-medium`) | Kokoro-82M |
|---|---|---|
| Runtime | onnxruntime on CPU, one 63 MB ONNX file, described upstream as optimized for the Raspberry Pi 4 | PyTorch (`kokoro` with `misaki`), or `kokoro-onnx` (about 300 MB model, or about 80 MB quantized) |
| Timing for lip-sync | **Per-phoneme sample counts** from the model (`include_alignments`) | Word-level `start_ts` and `end_ts` only in the PyTorch `KPipeline`, for English. The ONNX and JS paths don't expose alignments |
| Install weight | About 275 MB venv (measured) | PyTorch alone is far heavier |
| Quality | Good, slightly robotic, which suits DAEMON | Noticeably more natural |

Piper gives exact phoneme timing for the least memory and the least installed, which matters next to DAEMON's Ollama model on 8 GB. Kokoro would be the upgrade if voice quality matters more than RAM. Its word timestamps would then need splitting into phonemes, or the amplitude fallback.

### Sources
- Piper (OHF-Voice/piper1-gpl), the maintained successor of rhasspy/piper: https://github.com/OHF-Voice/piper1-gpl
- Piper alignment docs ("can be used for aligning speech with mouth movement"): https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/ALIGNMENTS.md
- Piper voices and model cards: https://huggingface.co/rhasspy/piper-voices (lessac: https://huggingface.co/rhasspy/piper-voices/blob/main/en/en_US/lessac/medium/MODEL_CARD)
- `piper-tts` wheels for macOS arm64: https://pypi.org/project/piper-tts/#files, and onnxruntime macOS arm64 wheels (Python 3.11+ for the current release): https://pypi.org/project/onnxruntime/#files
- Kokoro-82M: https://huggingface.co/hexgrad/Kokoro-82M. Its word timestamps (`KPipeline` tokens with `start_ts`/`end_ts`): https://github.com/hexgrad/kokoro/issues/150 and https://github.com/hexgrad/kokoro/blob/main/kokoro/pipeline.py
- On the ONNX and JS Kokoro paths not exposing alignment: https://ryanwelch.co.uk/blog/kokoro-word-timestamps/ and kokoro-onnx: https://github.com/thewh1teagle/kokoro-onnx
- Web Audio clock: https://developer.mozilla.org/en-US/docs/Web/API/BaseAudioContext/currentTime
- Mouth-shape set (Preston Blair and Rhubarb conventions): https://github.com/DanielSWolf/rhubarb-lip-sync#mouth-shapes

### Licenses to know about
- `piper-tts` is **GPL-3.0**. It's installed with pip as a separate dependency, not vendored into this repo. Keep that in mind if this project is ever distributed.
- The `en_US-lessac-medium` voice was trained on the Lessac Blizzard 2013 data, which is under a **research license**. That suits a personal, private experiment. For anything public or commercial, pick a voice whose model card has a permissive license and pass it with `--voice`.
- The face art (SVG, CSS and JS in `web/`) is original to this project. There are no third-party images, fonts or sounds.

---

## Tests (what was actually run, on Linux)

- `pytest` (`tests/`, 14 tests) covers the phoneme-to-viseme mapping, timeline continuity (cues end exactly at the audio length), mood rules, loopback-only binding, rejection of foreign `Host` headers and cross-origin requests, the silent fallback, and the adapter against a stand-in DAEMON that serves the same `/status`, `/ws` `fx_trigger` and `/say` shapes as project_daemon.
- Playwright (`e2e/face.spec.mjs`, 7 tests, headless Chromium) checks that:
  - all six moods render with distinct colour, brows, pupils and mouth, with screenshots
  - blinks, saccades and breathing happen on their own
  - the thinking animation shows
  - **lip-sync** works:
    - the mouth is driven by the Web Audio clock
    - the drawn viseme matches Piper's cue on 100% of frames
    - the mouth closes on every m/b/p and opens wide on open vowels
    - the best lag between mouth opening and audio loudness is within 80 ms (measured −20 to −30 ms across runs, matching the intended anticipation)
  - no request leaves `127.0.0.1`
  - `file://` standalone mode works
  - the layout fits a phone-sized viewport
- `e2e/record-demo.mjs` records the demo and muxes in the exact WAVs at their measured start times, using a one-frame white flash as the sync marker. It then **re-measures sync from the finished MP4**, comparing mouth height in pixels against the loudness of the muxed audio. Result: best lag 0 ms at 30 fps resolution.

The real DAEMON server wasn't run (it needs Ollama, ChromaDB and its macOS paths), so the adapter was tested only against the stand-in.
