from types import SimpleNamespace

import numpy as np
import pytest

import engineer
from conftest import RATE, noise

BASE_CHAIN = [{"id": "master.drive", "settings": {"gain_db": 1.0}},
              {"id": "master.clip", "settings": {"threshold_db": -2.0}}]


def lowmid_engineer(monkeypatch, outside, failure=None):
    """An engineer whose master is over the references at 250/500 Hz by `outside`. Each candidate's audio is its own
    array; (500 Hz, -1.5 dB) gives the best tone unless `failure` breaks one of its holds."""
    eng = engineer.Engineer.__new__(engineer.Engineer)
    eng.rate, eng.length = RATE, RATE
    eng.dense = np.ones(eng.length, dtype=bool)
    eng.TARGET_LUFS = -8
    eng.recipe = {"master": {"inserts": BASE_CHAIN}, "mix": {"inserts": []}, "decisions": [], "buses": []}
    baseline = noise(1)
    audio = {}

    def rendered(pool):
        s = eng.recipe["mix"]["inserts"][-1]["settings"]
        x = audio.setdefault((s["cutoff_frequency_hz"], s["gain_db"]), baseline.copy())
        return SimpleNamespace(nodes={"mix": (s, x)}, node_audio=lambda name: x)

    def spec(x):
        return next((k for k, v in audio.items() if v is x), None)

    def bands(x):
        k = spec(x)
        if k is None:
            return {"250": {"value": -10, "outside": outside[0]}, "500": {"value": -12, "outside": outside[1]},
                    "4000": {"value": -13, "outside": 0.0}}
        best = k == (500.0, -1.5)
        return {"250": {"value": -10, "outside": 0.0}, "500": {"value": -12, "outside": 0.0 if best else 0.28},
                "4000": {"value": -13, "outside": 0.24 if best and failure == "octave growth" else 0.0}}

    def punch(x, *args):
        weak = spec(x) == (500.0, -1.5) and failure == "prominence"
        return {"kick_low": 10.0, "kick_click": 5.0, "snare_body": 9.4 if weak else 10.0, "snare_crack": 4.0}

    monkeypatch.setattr(eng, "mixer", lambda: SimpleNamespace(render=lambda pool: (baseline, baseline)))
    monkeypatch.setattr(eng, "rendered", rendered)
    monkeypatch.setattr(eng, "drum_times", lambda m: (np.array([0.2, 0.4, 0.6, 0.8]),) * 2)
    monkeypatch.setattr(eng, "trial", lambda mix, key, clip_db: (mix, [{"id": "chain", "for": dict(key)}], -8.0))
    monkeypatch.setattr(eng, "reference_bands", bands)
    monkeypatch.setattr(eng, "crest_loss", lambda mix, out, *a: {
        "snare_body": 3.1 if spec(out) == (500.0, -1.5) and failure == "crest" else 2.9})
    monkeypatch.setattr(engineer, "punch_of", punch)
    monkeypatch.setattr(engineer, "attack_peaks", lambda x, *args: {
        "kick_low": -10.0, "snare_body": -4.6 if spec(x) == (500.0, -1.5) and failure == "absolute peak" else -4.0})
    return eng, audio


def test_not_needed_when_the_low_mids_sit_inside_the_references(monkeypatch):
    eng, audio = lowmid_engineer(monkeypatch, (0.0, -0.3))
    eng.lowmid_stage(None)
    assert audio == {}
    assert eng.recipe["mix"]["inserts"] == [] and eng.recipe["master"]["inserts"] == BASE_CHAIN


def test_tries_the_most_over_octave_and_the_point_between_them(monkeypatch):
    eng, audio = lowmid_engineer(monkeypatch, (0.1, 0.4))
    eng.lowmid_stage(None)
    assert list(audio) == [(500.0, -0.75), (500.0, -1.5), (353.55, -0.75), (353.55, -1.5)]


@pytest.mark.parametrize("failure", [None, "prominence", "absolute peak", "crest", "octave growth"])
def test_keeps_the_best_held_candidate(monkeypatch, failure):
    eng, _ = lowmid_engineer(monkeypatch, (0.1, 0.4), failure)
    eng.lowmid_stage(None)
    kept = eng.recipe["mix"]["inserts"][0]["settings"]
    # Every other candidate leaves 0.28 dB at 500 Hz, just enough tone gain to pass, so the stage falls back to the
    # first of them rather than to nothing.
    assert (kept["cutoff_frequency_hz"], kept["gain_db"]) == ((500.0, -1.5) if failure is None else (500.0, -0.75))
    assert eng.recipe["master"]["inserts"] == [{"id": "chain", "for": kept}]


def test_rolls_back_when_the_tone_gain_is_too_small(monkeypatch):
    eng, _ = lowmid_engineer(monkeypatch, (0.0, 0.15))
    eng.lowmid_stage(None)
    assert eng.recipe["mix"]["inserts"] == [] and eng.recipe["master"]["inserts"] == BASE_CHAIN
    assert eng.recipe["decisions"][-1]["outcome"] == "dropped: did not work"
