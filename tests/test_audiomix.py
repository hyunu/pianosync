"""Audio assembly tests."""

from __future__ import annotations

import numpy as np
import pytest

from pianosync.core.alignment import TimeMap
from pianosync.core.transitions import Segment
from pianosync.video.audiomix import assemble_audio


def _time_map(a_times, b_times, a_to_b, b_to_a):
    return TimeMap(
        a_times=np.asarray(a_times, dtype=float),
        b_times=np.asarray(b_times, dtype=float),
        a_to_b_sec=np.asarray(a_to_b, dtype=float),
        b_to_a_sec=np.asarray(b_to_a, dtype=float),
    )


def _segments():
    return [
        Segment(0, "A", 0.0, 2.0, 0.0, 1.6, 0.9, "interval"),
        Segment(1, "B", 2.0, 4.0, 1.6, 3.2, 0.9, "interval"),
        Segment(2, "A", 4.0, 6.0, 3.2, 4.6, 0.9, "interval"),
    ]


def _tm():
    a = np.linspace(0, 6, 601)
    b = a * 0.8
    return _time_map(a, a, b, a / 0.8)


def test_audio_A_mode_length_and_values():
    sr = 8000
    a = np.ones(int(6.0 * sr), dtype=np.float32) * 0.5
    b = np.ones(int(6.0 * sr), dtype=np.float32) * 0.1
    out, out_sr = assemble_audio(_segments(), _tm(), a, sr, b, sr, audio_mode="A")
    assert out_sr == sr
    assert abs(out.size - int(6.0 * sr)) <= 2
    assert np.allclose(out[1000], 0.5, atol=1e-3)


def test_audio_aligned_switches_source():
    sr = 8000
    a = np.ones(int(6.0 * sr), dtype=np.float32) * 0.5
    b = np.ones(int(6.0 * sr), dtype=np.float32) * 0.1
    out, _ = assemble_audio(_segments(), _tm(), a, sr, b, sr, audio_mode="aligned")
    # Segment 1 (B source) spans output 2.0..4.0 s.
    mid = out[int(3.0 * sr)]
    assert abs(mid - 0.1) < 0.05


def test_crossfade_shortens_audio():
    sr = 8000
    a = np.ones(int(6.0 * sr), dtype=np.float32) * 0.5
    b = np.ones(int(6.0 * sr), dtype=np.float32) * 0.5
    out, _ = assemble_audio(
        _segments(), _tm(), a, sr, b, sr, audio_mode="A", effect="crossfade", effect_duration=0.5
    )
    expected = 6.0 * sr - 2 * 0.5 * sr
    assert abs(out.size - expected) < 10


def test_xfade_family_shortens_audio():
    # Any xfade-family effect (not just "crossfade") overlaps the audio.
    sr = 8000
    a = np.ones(int(6.0 * sr), dtype=np.float32) * 0.5
    b = np.ones(int(6.0 * sr), dtype=np.float32) * 0.5
    out, _ = assemble_audio(
        _segments(), _tm(), a, sr, b, sr, audio_mode="A", effect="dissolve", effect_duration=0.5
    )
    expected = 6.0 * sr - 2 * 0.5 * sr
    assert abs(out.size - expected) < 10


def test_dip_effect_keeps_length():
    # Dip-to-colour effects (fadeblack/fadewhite) preserve the output length.
    sr = 8000
    a = np.ones(int(6.0 * sr), dtype=np.float32) * 0.5
    b = np.ones(int(6.0 * sr), dtype=np.float32) * 0.5
    out, _ = assemble_audio(
        _segments(), _tm(), a, sr, b, sr, audio_mode="A", effect="fadewhite", effect_duration=0.5
    )
    assert abs(out.size - int(6.0 * sr)) <= 2


def test_aligned_audio_plays_each_source_at_native_speed():
    """Aligned audio must follow the picture: 1x from the segment in-point.

    The time map here runs B at 2x. Warping B onto the A clock (the old
    behaviour) would play B's 4-8 s window; the rendered video actually plays
    B's 1-3 s window, so the audio has to match that.
    """
    sr = 8000
    a = np.zeros(int(6.0 * sr), dtype=np.float32)
    t = np.arange(int(8.0 * sr), dtype=np.float32) / sr
    b = np.sin(2 * np.pi * 220 * t).astype(np.float32)
    segs = [
        Segment(0, "A", 0.0, 2.0, 0.0, 2.0, 0.9, "interval"),
        Segment(1, "B", 2.0, 4.0, 1.0, 3.0, 0.9, "interval", source_index=1, src_start=1.0),
    ]
    a_axis = np.linspace(0, 8, 801)
    tm = _time_map(a_axis, a_axis, a_axis * 2.0, a_axis / 2.0)
    out, _ = assemble_audio(segs, tm, a, sr, b, sr, audio_mode="aligned")
    got = out[int(2.15 * sr) : int(3.85 * sr)]
    expected = b[int(1.15 * sr) : int(2.85 * sr)]
    assert got.size == expected.size
    assert np.allclose(got, expected, atol=1e-5)


def test_aligned_audio_switches_at_each_cut():
    sr = 8000
    a = np.zeros(int(6.0 * sr), dtype=np.float32)
    b = np.zeros(int(8.0 * sr), dtype=np.float32)
    # Put a marker 1.2 s into B; aligned audio must reach it 1.2 s after the cut.
    b[int(1.2 * sr)] = 1.0
    segs = [
        Segment(0, "A", 0.0, 2.0, 0.0, 2.0, 0.9, "interval"),
        Segment(1, "B", 2.0, 4.0, 1.0, 3.0, 0.9, "interval", source_index=1, src_start=1.0),
    ]
    a_axis = np.linspace(0, 8, 801)
    tm = _time_map(a_axis, a_axis, a_axis * 2.0, a_axis / 2.0)
    out, _ = assemble_audio(segs, tm, a, sr, b, sr, audio_mode="aligned")
    marker = int((2.0 + 0.2) * sr)  # B's marker sits 1.2 s in, i.e. 0.2 s after src_start.
    assert abs(float(out[marker - 2 : marker + 3].max()) - 1.0) < 1e-3


def test_empty_mode_returns_empty():
    sr = 8000
    a = np.ones(int(6.0 * sr), dtype=np.float32)
    out, _ = assemble_audio(_segments(), _tm(), a, sr, a, sr, audio_mode="none")
    assert out.size == 0


def test_aligned_mode_has_no_boundary_click():
    # Two sources with opposite DC offset: a hard cut would jump by ~1.0.
    sr = 8000
    a = np.full(int(6.0 * sr), 0.5, dtype=np.float32)
    b = np.full(int(6.0 * sr), -0.5, dtype=np.float32)
    out, _ = assemble_audio(_segments(), _tm(), a, sr, b, sr, audio_mode="aligned")
    max_jump = float(np.max(np.abs(np.diff(out))))
    assert max_jump < 0.05, f"click detected at a boundary (jump={max_jump:.3f})"


def test_cut_mode_keeps_boundary_amplitude():
    # Mode A is a single continuous performance: cuts must not dip to silence.
    sr = 8000
    a = np.full(int(6.0 * sr), 0.5, dtype=np.float32)
    b = np.full(int(6.0 * sr), 0.1, dtype=np.float32)
    out, _ = assemble_audio(_segments(), _tm(), a, sr, b, sr, audio_mode="A")
    boundary = int(2.0 * sr)
    window = out[boundary - 200 : boundary + 200]
    assert np.min(window) > 0.4
    assert float(np.max(np.abs(np.diff(out)))) < 0.05
