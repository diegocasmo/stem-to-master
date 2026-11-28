from types import SimpleNamespace

import numpy as np
import pytest

import engineer
from conftest import RATE, noise


def test_masking_owner_follows_hit_band_power_of_steady_sources():
    eng = engineer.Engineer.__new__(engineer.Engineer)
    eng.rate = RATE
    eng.length = RATE * 2
    eng.dense = np.ones(eng.length, dtype=bool)
    t = np.arange(eng.length) / RATE
    signals = {"snare": np.sin(2 * np.pi * 4700 * t), "synths": np.sin(2 * np.pi * 4700 * t),
               "gtr": 4 * np.sin(2 * np.pi * 500 * t), "bass": 0.5 * np.sin(2 * np.pi * 3200 * t)}
    mixer = SimpleNamespace(node_audio=lambda name: signals[name][None].astype(np.float32))
    eng.recipe = {"buses": [{"name": name, "out": "mix", "fader_db": 0.0, "pan": 0.0} for name in signals]}
    owner, hz, _ = eng.masking_owner(mixer, "snare", np.array([0.3, 0.7, 1.1, 1.5]))
    assert owner == "synths"
    assert 4000 < hz < 5300


@pytest.mark.parametrize("failure", [None, "prominence", "other punch", "absolute peak", "crest", "tone", "source"])
def test_masking_cut_keeps_only_a_held_improvement(monkeypatch, failure):
    eng = engineer.Engineer.__new__(engineer.Engineer)
    eng.rate = RATE
    eng.length = RATE
    eng.dense = np.ones(eng.length, dtype=bool)
    eng.TARGET_LUFS = -8
    baseline = noise(1)
    candidate = baseline.copy()
    base_chain = [{"id": "master.drive", "settings": {"gain_db": 1.0}},
                  {"id": "master.clip", "settings": {"threshold_db": -2.0}}]
    replacement_chain = [{"id": "changed"}]
    eng.recipe = {"master": {"inserts": base_chain}, "decisions": [],
                  "buses": [{"name": "gtr", "inserts": []}]}
    times = np.array([0.2, 0.4, 0.6, 0.8])
    mixer = SimpleNamespace(render=lambda pool: (baseline, baseline))
    trial = SimpleNamespace(nodes={"mix": ("key", candidate)}, node_audio=lambda name: candidate)
    monkeypatch.setattr(eng, "mixer", lambda: mixer)
    monkeypatch.setattr(eng, "rendered", lambda pool: trial)
    monkeypatch.setattr(eng, "drum_times", lambda m: (times, times))
    monkeypatch.setattr(eng, "masking_owner", lambda *args: ("gtr", 3500, {"gtr": -30}))
    monkeypatch.setattr(eng, "leaf_out", lambda m, name: (
        baseline * 0.5 if m is trial and failure == "source" else baseline))
    monkeypatch.setattr(eng, "trial", lambda *args, **kwargs: (candidate, replacement_chain, -8.0))
    monkeypatch.setattr(eng, "reference_bands", lambda x: {
        "4000": {"value": -10, "outside": 2 if x is candidate and failure == "tone" else 1}})
    monkeypatch.setattr(eng, "crest_loss", lambda *args: {"snare_body": 3.1 if failure == "crest" else 2.9})

    def punch(x, *args):
        crack = 4.0 if x is baseline else 4.4 if failure == "prominence" else 4.6
        kick = 9.4 if x is candidate and failure == "other punch" else 10.0
        return {"kick_low": kick, "kick_click": 5.0, "snare_body": 10.0, "snare_crack": crack}

    monkeypatch.setattr(engineer, "punch_of", punch)
    monkeypatch.setattr(engineer, "attack_peaks", lambda x, *args: {
        "kick_low": -10.0, "snare_crack": -15.6 if x is candidate and failure == "absolute peak" else -15.0})
    eng.masking_stage(None)
    if failure is None:
        assert [i["settings"]["gain_db"] for i in eng.bus("gtr")["inserts"]] == [-1.5]
        assert eng.recipe["master"]["inserts"] == replacement_chain
    else:
        assert eng.bus("gtr")["inserts"] == []
        assert eng.recipe["master"]["inserts"] == base_chain
