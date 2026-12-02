"""Turn phoneme alignments into a mouth-shape (viseme) timeline.

Piper (with ``include_alignments=True``) reports, for every phoneme it spoke,
how many audio samples that phoneme occupies. Those sample counts add up to the
exact length of the audio, so we can place each mouth shape on the audio clock
without guessing.

The viseme set is deliberately small (10 shapes). It follows the common
"Preston Blair"-style grouping used by most 2D lip-sync tools.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, asdict
from typing import Iterable, List, Sequence, Tuple

VISEMES = ("rest", "AI", "E", "O", "U", "MBP", "FV", "L", "TH", "WQ", "etc")

# IPA symbol -> viseme. Anything not listed falls back to "etc"
# (a generic slightly-open, teeth-together mouth used for t/d/k/g/s/z/n/...).
_IPA_TO_VISEME = {}
for chars, vis in [
    ("aɑɐæʌaɒ", "AI"),     # open vowels
    ("eɛɪiɨəɜɚɝy", "E"),   # spread / mid vowels
    ("oɔ", "O"),           # rounded open-mid
    ("uʊɯ", "U"),          # close rounded
    ("mbpɱ", "MBP"),       # lips closed
    ("fv", "FV"),          # lower lip under teeth
    ("lɫɹrɾɻ", "L"),       # tongue up, mouth a bit open
    ("θð", "TH"),          # tongue between teeth
    ("wʍ", "WQ"),          # pursed
]:
    for ch in chars:
        _IPA_TO_VISEME[ch] = vis

_SILENT = set(" ^$_.,;:!?…—–-\"'()\n\t")
_MODIFIERS = set("ˈˌːˑ̃ʰʲ̩̯͡")  # stress/length/diacritics: no shape of their own


def phoneme_to_viseme(ph: str) -> str:
    """Map one IPA phoneme (possibly multi-char) to a viseme name."""
    ph = "".join(c for c in ph if c not in _MODIFIERS)
    if not ph:
        return ""  # pure modifier, merged into neighbour
    if all(c in _SILENT for c in ph):
        return "rest"
    return _IPA_TO_VISEME.get(ph[0], "etc")


@dataclass
class Cue:
    t: float      # start time in seconds from the start of the clip
    dur: float    # duration in seconds
    v: str        # viseme name
    ph: str = ""  # source phoneme(s), for debugging

    def to_dict(self):
        d = asdict(self)
        d["t"] = round(self.t, 4)
        d["dur"] = round(self.dur, 4)
        return d


def build_timeline(
    alignments: Iterable[Tuple[str, int]],
    sample_rate: int,
    offset_s: float = 0.0,
    min_cue_s: float = 0.035,
) -> List[Cue]:
    """Build a viseme timeline from (phoneme, num_samples) pairs.

    * Stress/length marks are merged into the following phoneme.
    * Consecutive identical visemes are merged.
    * Cues shorter than ``min_cue_s`` are folded into their neighbour so the
      mouth doesn't flicker faster than the eye can follow.
    """
    cues: List[Cue] = []
    t = offset_s
    pending = 0.0  # time from modifier marks waiting to attach to the next phoneme
    pending_ph = ""
    for ph, n in alignments:
        dur = float(n) / float(sample_rate)
        vis = phoneme_to_viseme(ph)
        if vis == "":
            pending += dur
            pending_ph += ph
            continue
        start = t
        total = dur + pending
        label = pending_ph + ph
        pending, pending_ph = 0.0, ""
        if cues and cues[-1].v == vis:
            cues[-1].dur += total
            cues[-1].ph += label
        else:
            cues.append(Cue(start, total, vis, label))
        t += total
    if pending and cues:
        cues[-1].dur += pending

    # Fold very short cues into the previous one (keep closures: MBP matters).
    folded: List[Cue] = []
    for c in cues:
        if folded and c.dur < min_cue_s and c.v not in ("MBP",):
            folded[-1].dur += c.dur
            continue
        if folded and folded[-1].v == c.v:
            folded[-1].dur += c.dur
            continue
        folded.append(c)
    return folded


_WORD_RE = re.compile(r"[A-Za-z']+|[.,!?;:]")


def estimate_timeline_from_text(text: str, wpm: float = 165.0) -> List[Cue]:
    """Fallback when no TTS engine is installed: a rough, letter-based timeline.

    Used only so the face still "talks" (silently) without Piper. It is not
    accurate lip-sync and the UI labels it as such.
    """
    letter_map = {
        **{c: "AI" for c in "a"}, **{c: "E" for c in "eiy"}, **{c: "O" for c in "o"},
        **{c: "U" for c in "u"}, **{c: "MBP" for c in "mbp"}, **{c: "FV" for c in "fv"},
        **{c: "L" for c in "lr"}, **{c: "WQ" for c in "wq"},
    }
    cues: List[Cue] = []
    t = 0.15
    sec_per_word = 60.0 / wpm
    for tok in _WORD_RE.findall(text):
        if tok in ".!?":
            cues.append(Cue(t, 0.35, "rest", tok)); t += 0.35; continue
        if tok in ",;:":
            cues.append(Cue(t, 0.18, "rest", tok)); t += 0.18; continue
        letters = [c for c in tok.lower() if c.isalpha()]
        per = sec_per_word / max(len(letters), 1)
        for c in letters:
            v = letter_map.get(c, "etc")
            if cues and cues[-1].v == v:
                cues[-1].dur += per
            else:
                cues.append(Cue(t, per, v, c))
            t += per
        cues.append(Cue(t, 0.04, "rest", " ")); t += 0.04
    return cues


def viseme_at(cues: Sequence[Cue], t: float) -> str:
    for c in cues:
        if c.t <= t < c.t + c.dur:
            return c.v
    return "rest"
