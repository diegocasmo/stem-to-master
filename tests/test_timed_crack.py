from types import SimpleNamespace

import numpy as np
import pytest

import engineer
from conftest import RATE, noise

STATIC = {"id": "snare.crack", "plugin": "PeakFilter", "settings": {"gain_db": 6}}
RING = {"id": "snare.ring-cut"}
BASE_CHAIN = [{"id": "master.drive", "settings": {"gain_db": 1.0}},
              {"id": "master.clip", "settings": {"threshold_db": -2.0}}]
NEW_CHAIN = [{"id": "master.drive", "settings": {"gain_db": 2.0}}]


def timed_engineer(monkeypatch, failure=None, static=True, crack=4.0, sample_only=False):
    eng = engineer.Engineer.__new__(engineer.Engineer)
    eng.rate, eng.length = RATE, RATE
    eng.dense = np.ones(eng.length, dtype=bool)
    eng.TARGET_LUFS = -7.5
    eng._last_drive = 3.0
    eng.recipe = {"master": {"inserts": BASE_CHAIN}, "decisions": [],
                  "tracks": [{"group": "snare", "sample": sample_only}],
                  "buses": [{"name": "snare", "inserts": [RING, STATIC] if static else [RING]}]}
    baseline, candidate = noise(1), noise(1, seed=1)
    times = np.array([0.002, 0.032, 0.2, 0.6])
    trials = []
    p0 = {"kick_low": 10.0, "kick_click": 4.0, "snare_body": 10.0, "snare_crack": crack}
    p1 = p0 | {"snare_crack": crack + (0.74 if failure == "crack" else 1.0)}
    if failure == "punch":
        p1["kick_click"] = 3.49
    if failure == "punch_floor":
        p0["kick_low"], p1["kick_low"] = 8.6, 8.4
    peaks0 = {"kick_low": -5.0, "kick_click": -12.0, "snare_body": -5.0, "snare_crack": -14.0}
    peaks1 = peaks0 | {"snare_crack": -13.51 if failure == "crack_peak" else -13.4}
    if failure == "absolute_peaks":
        peaks1["snare_body"] = -5.51
    tone0 = {"31.5": {"value": -16, "outside": -6.0}, "125": {"value": -5, "outside": 0.0}}
    tone1 = {"31.5": {"value": -16, "outside": -5.91}, "125": {"value": -5, "outside": 0.1}}
    if failure == "tone":
        tone1["31.5"]["outside"] = -5.92
    if failure == "octave":
        tone1["31.5"]["outside"], tone1["125"]["outside"] = -5.5, 0.21

    def trial(mix, key, clip_db):
        trials.append((eng.bus("snare")["inserts"], eng._last_drive, clip_db))
        eng._last_drive = 2.0
        if failure == "trial":
            raise RuntimeError("master missed target")
        return candidate, NEW_CHAIN, -7.44 if failure == "loudness" else -7.5

    monkeypatch.setattr(eng, "mixer", lambda: SimpleNamespace(render=lambda pool: (baseline, baseline)))
    monkeypatch.setattr(eng, "rendered", lambda pool: SimpleNamespace(
        nodes={"mix": ("mix", candidate)}, node_audio=lambda name: candidate))
    monkeypatch.setattr(eng, "drum_times", lambda m: (times, times))
    monkeypatch.setattr(eng, "trial", trial)
    monkeypatch.setattr(eng, "reference_bands", lambda x: tone0 if x is baseline else tone1)
    monkeypatch.setattr(eng, "crest_loss", lambda *a: {"snare_body": 2.91 if failure == "crest" else 2.89})
    monkeypatch.setattr(engineer, "punch_of", lambda x, *a: p0 if x is baseline else p1)
    monkeypatch.setattr(engineer, "attack_peaks", lambda x, *a: peaks0 if x is baseline else peaks1)
    widths = iter([-11.9, -12.1] if failure == "width_floor" else [-5.0, -5.51 if failure == "width" else -5.1])
    monkeypatch.setattr(engineer.meters, "side_mid_db", lambda x: next(widths))
    monkeypatch.setattr(engineer.meters, "true_peak_db", lambda x: -0.99 if failure == "true_peak" else -1.19)
    return eng, trials


@pytest.mark.parametrize("static, crack, sample_only", [(False, 4.0, False), (True, 7.0, False), (True, 4.0, True)])
def test_no_trial_without_static_boost_body_mic_or_remaining_deficit(monkeypatch, static, crack, sample_only):
    eng, trials = timed_engineer(monkeypatch, static=static, crack=crack, sample_only=sample_only)
    eng.timed_crack_stage(None)
    assert not trials
    assert eng.bus("snare")["inserts"] == ([RING, STATIC] if static else [RING])
    assert eng.recipe["master"]["inserts"] == BASE_CHAIN


def test_replaces_static_bell_with_one_ride_and_keeps_master(monkeypatch):
    eng, trials = timed_engineer(monkeypatch)
    eng.timed_crack_stage(None)

    inserts = eng.bus("snare")["inserts"]
    assert len(trials) == 1 and trials[0] == (inserts, 1.0, -2.0)
    assert inserts[0] == RING and len(inserts) == 2
    ride = inserts[1]
    assert ride["id"] == "snare.timed-crack" and ride["plugin"] == "Ride"
    settings = ride["settings"]
    assert settings["band_hz"] == [2000, 8000] and settings["ramp_ms"] == 4
    np.testing.assert_allclose(settings["segments"], [[0.0, 0.057, 6.0], [0.192, 0.225, 6.0], [0.592, 0.625, 6.0]])
    assert eng.recipe["master"]["inserts"] == NEW_CHAIN
    assert eng.recipe["decisions"][-1]["outcome"] == "kept"


@pytest.mark.parametrize("failure", [
    "crack", "crack_peak", "tone", "octave", "punch", "punch_floor", "absolute_peaks",
    "crest", "width", "width_floor", "true_peak", "loudness", "trial",
])
def test_rolls_back_all_mutations_when_trial_fails(monkeypatch, failure):
    eng, trials = timed_engineer(monkeypatch, failure=failure)
    eng.timed_crack_stage(None)
    assert len(trials) == 1
    assert eng.bus("snare")["inserts"] == [RING, STATIC]
    assert eng.recipe["master"]["inserts"] == BASE_CHAIN and eng._last_drive == 3.0
    assert eng.recipe["decisions"][-1]["outcome"].startswith("dropped:")
