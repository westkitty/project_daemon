from daemon_face.visemes import build_timeline, phoneme_to_viseme, estimate_timeline_from_text, viseme_at


def test_phoneme_mapping():
    assert phoneme_to_viseme("m") == "MBP"
    assert phoneme_to_viseme("f") == "FV"
    assert phoneme_to_viseme("ɑ") == "AI"
    assert phoneme_to_viseme("u") == "U"
    assert phoneme_to_viseme(" ") == "rest"
    assert phoneme_to_viseme("ˈ") == ""          # stress mark merges into next phoneme
    assert phoneme_to_viseme("k") == "etc"


def test_timeline_is_contiguous_and_matches_audio_length():
    sr = 22050
    pairs = [("^", 1536), ("h", 768), ("ə", 1536), ("l", 512), ("ˈ", 2304), ("o", 2048),
             ("ʊ", 2048), (" ", 1024), ("m", 1024), ("i", 2000), (".", 2304), ("$", 2304)]
    cues = build_timeline(pairs, sr)
    total = sum(n for _, n in pairs) / sr
    assert abs((cues[-1].t + cues[-1].dur) - total) < 1e-6
    for a, b in zip(cues, cues[1:]):
        assert abs((a.t + a.dur) - b.t) < 1e-6, (a, b)
        assert a.v != b.v
    # the stress mark's time belongs to the following vowel
    o = next(c for c in cues if c.v == "O")
    assert "ˈ" in o.ph
    assert viseme_at(cues, o.t + 0.001) == "O"


def test_text_fallback_produces_timeline():
    cues = estimate_timeline_from_text("Hello, world. Mmm.")
    assert cues and any(c.v == "MBP" for c in cues)
