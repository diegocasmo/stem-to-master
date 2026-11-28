from types import SimpleNamespace

import numpy as np
import pytest

import engineer
from conftest import RATE, noise

BASE_CHAIN = [{"id": "master.drive", "settings": {"gain_db": 1.0}},
              {"id": "master.clip", "settings": {"threshold_db": -2.0}}]


def lowband_engineer(monkeypatch, outside, guitars=True, best=None, weak=None):
    """An engineer whose master is over the references at 63/125 Hz by `outside`. Each candidate (bus, Hz, dB) renders
    its own array; `best` leaves no tone gap, every other candidate leaves 0.28 dB at 125 Hz, and `weak` loses snare
    body prominence."""
    eng = engineer.Engineer.__new__(engineer.Engineer)
    eng.rate, eng.length = RATE, RATE
    eng.dense = np.ones(eng.length, dtype=bool)
    eng.TARGET_LUFS = -8
    eng.recipe = {"master": {"inserts": BASE_CHAIN}, "mix": {"inserts": []}, "decisions": [],
                  "buses": [{"name": "gtr", "inserts": []}] if guitars else []}
    baseline = noise(1)
    audio = {}

    def rendered(pool):
        gtr = eng.recipe["buses"][0]["inserts"] if guitars else []
        bus, inserts = ("gtr", gtr) if gtr else ("mix", eng.recipe["mix"]["inserts"])
        s = inserts[-1]["settings"]
        x = audio.setdefault((bus, s["cutoff_frequency_hz"], s["gain_db"]), baseline.copy())
        return SimpleNamespace(nodes={"mix": (s, x)}, node_audio=lambda name: x)

    def spec(x):
        return next((k for k, v in audio.items() if v is x), None)

    def bands(x):
        k = spec(x)
        if k is None:
            return {"63": {"value": -6, "outside": outside[0]}, "125": {"value": -5, "outside": outside[1]}}
        return {"63": {"value": -6, "outside": 0.0}, "125": {"value": -5, "outside": 0.0 if k == best else 0.28}}

    monkeypatch.setattr(eng, "mixer", lambda: SimpleNamespace(render=lambda pool: (baseline, baseline)))
    monkeypatch.setattr(eng, "rendered", rendered)
    monkeypatch.setattr(eng, "drum_times", lambda m: (np.array([0.2, 0.4, 0.6, 0.8]),) * 2)
    monkeypatch.setattr(eng, "trial", lambda mix, key, clip_db: (mix, [{"id": "chain", "for": dict(key)}], -8.0))
    monkeypatch.setattr(eng, "reference_bands", bands)
    monkeypatch.setattr(eng, "crest_loss", lambda mix, out, *a: {"snare_body": 2.9})
    monkeypatch.setattr(engineer, "punch_of", lambda x, *a: {
        "kick_low": 10.0, "kick_click": 5.0, "snare_body": 9.4 if spec(x) == weak else 10.0, "snare_crack": 4.0})
    monkeypatch.setattr(engineer, "attack_peaks", lambda x, *a: {"kick_low": -10.0, "snare_body": -4.0})
    return eng, audio


def test_not_needed_when_the_low_octaves_sit_inside_the_references(monkeypatch):
    eng, audio = lowband_engineer(monkeypatch, (0.0, -1.0))
    eng.lowband_stage(None)
    assert audio == {}
    assert eng.recipe["mix"]["inserts"] == [] and eng.recipe["master"]["inserts"] == BASE_CHAIN


@pytest.mark.parametrize("outside, guitars, tried", [
    ((0.1, 0.4), True, [("gtr", 150.0, -1.0), ("mix", 125.0, -0.5)]),
    ((0.1, 0.4), False, [("mix", 125.0, -1.0), ("mix", 125.0, -0.5)]),
    ((1.8, 0.4), True, [("mix", 63.0, -1.0), ("mix", 63.0, -0.5)]),
])
def test_two_candidates_at_the_most_over_octave(monkeypatch, outside, guitars, tried):
    eng, audio = lowband_engineer(monkeypatch, outside, guitars)
    eng.lowband_stage(None)
    assert list(audio) == tried


@pytest.mark.parametrize("weak", [None, ("gtr", 150.0, -1.0)])
def test_keeps_the_best_held_candidate_on_its_own_bus(monkeypatch, weak):
    eng, _ = lowband_engineer(monkeypatch, (0.1, 0.4), best=("gtr", 150.0, -1.0), weak=weak)
    eng.lowband_stage(None)
    gtr, mix = eng.recipe["buses"][0]["inserts"], eng.recipe["mix"]["inserts"]
    kept = (gtr or mix)[0]["settings"]
    if weak is None:
        assert mix == [] and kept == engineer.Engineer.LOWBAND_SHELF
    else:
        assert gtr == [] and (kept["cutoff_frequency_hz"], kept["gain_db"]) == (125.0, -0.5)
    assert eng.recipe["master"]["inserts"] == [{"id": "chain", "for": kept}]


def test_rolls_back_when_the_tone_gain_is_too_small(monkeypatch):
    eng, _ = lowband_engineer(monkeypatch, (0.0, 0.15))
    eng.lowband_stage(None)
    assert eng.recipe["buses"][0]["inserts"] == [] and eng.recipe["mix"]["inserts"] == []
    assert eng.recipe["master"]["inserts"] == BASE_CHAIN
    assert eng.recipe["decisions"][-1]["outcome"] == "dropped: did not work"
