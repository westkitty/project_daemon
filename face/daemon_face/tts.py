"""Offline text-to-speech with phoneme timing.

Primary engine: Piper (https://github.com/OHF-Voice/piper1-gpl), an ONNX VITS
voice that runs on CPU. With ``include_alignments=True`` Piper returns, for each
phoneme, the number of audio samples it occupies; we turn that into a viseme
timeline (see visemes.py).

If Piper or the voice file is missing, the engine reports ``available=False``
and the server falls back to a silent, text-estimated timeline so the face
still works (and says so in the UI). Nothing here ever touches the network.
"""
from __future__ import annotations

import io
import logging
import threading
import time
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from .visemes import Cue, build_timeline, estimate_timeline_from_text

log = logging.getLogger("daemon_face.tts")


@dataclass
class Utterance:
    text: str
    wav_bytes: Optional[bytes]
    sample_rate: int
    duration: float
    cues: List[Cue]
    engine: str
    synth_seconds: float = 0.0
    phonemes: List[List] = field(default_factory=list)


class PiperEngine:
    def __init__(self, voice_path: Optional[Path], length_scale: float = 1.0):
        self.voice_path = Path(voice_path) if voice_path else None
        self.length_scale = length_scale
        self._voice = None
        self._lock = threading.Lock()
        self.error: Optional[str] = None
        self._load()

    @property
    def available(self) -> bool:
        return self._voice is not None

    def _load(self):
        if not self.voice_path or not self.voice_path.exists():
            self.error = f"voice file not found: {self.voice_path}"
            log.warning("Piper voice not found (%s); using silent fallback", self.voice_path)
            return
        try:
            from piper import PiperVoice  # type: ignore
        except Exception as exc:  # pragma: no cover - depends on install
            self.error = f"piper-tts not installed: {exc}"
            log.warning("piper-tts not importable (%s); using silent fallback", exc)
            return
        t0 = time.perf_counter()
        self._voice = PiperVoice.load(str(self.voice_path), include_alignments=True)
        log.info("Loaded Piper voice %s in %.2fs", self.voice_path.name, time.perf_counter() - t0)

    def synthesize(self, text: str) -> Utterance:
        if not self.available:
            cues = estimate_timeline_from_text(text)
            dur = (cues[-1].t + cues[-1].dur) if cues else 0.5
            return Utterance(text, None, 0, dur, cues, "text-estimate (no audio)")

        from piper import SynthesisConfig  # type: ignore

        cfg = SynthesisConfig(length_scale=self.length_scale)
        t0 = time.perf_counter()
        pcm = bytearray()
        cues: List[Cue] = []
        phonemes: List[List] = []
        sr = 22050
        offset_samples = 0
        with self._lock:
            for chunk in self._voice.synthesize(text, cfg, include_alignments=True):
                sr = chunk.sample_rate
                n = len(chunk.audio_int16_array)
                if chunk.phoneme_alignments:
                    pairs = [(a.phoneme, int(a.num_samples)) for a in chunk.phoneme_alignments]
                else:  # model without alignment output: even split as a last resort
                    per = n // max(len(chunk.phonemes), 1)
                    pairs = [(p, per) for p in chunk.phonemes]
                phonemes.extend([p, s] for p, s in pairs)
                cues.extend(build_timeline(pairs, sr, offset_s=offset_samples / sr))
                pcm.extend(chunk.audio_int16_bytes)
                offset_samples += n
        # merge identical neighbours across sentence boundaries
        merged: List[Cue] = []
        for c in cues:
            if merged and merged[-1].v == c.v:
                merged[-1].dur = c.t + c.dur - merged[-1].t
            else:
                merged.append(c)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes(bytes(pcm))
        dur = offset_samples / sr
        return Utterance(text, buf.getvalue(), sr, dur, merged, "piper",
                         time.perf_counter() - t0, phonemes)
