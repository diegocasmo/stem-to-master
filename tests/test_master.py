import pytest
import soundfile

import engineer
from conftest import RATE, kicks, needs_plugins, noise


@needs_plugins
def test_export_releases_only_a_master_at_profile_loudness_under_the_true_peak_ceiling(tmp_path, monkeypatch):
    (tmp_path / "stems").mkdir()
    soundfile.write(tmp_path / "stems" / "Kick.wav", kicks(8), RATE, subtype="PCM_24")
    soundfile.write(tmp_path / "stems" / "Gtr.wav", noise(8, level=0.03).T, RATE, subtype="PCM_24")
    eng = engineer.Engineer(tmp_path, workers=1)
    eng.dense = eng.full_band_frames()
    # Punch gates are left out: a synthetic kick cannot keep real punch at release loudness, and this test is about
    # loudness and true peak deciding the release.
    monkeypatch.setattr(engineer, "punch_of", lambda *args: {})
    monkeypatch.setattr(eng, "crest_loss", lambda *args: {})
    mixer = eng.rendered(None)
    _, chain, _ = eng.trial(mixer.nodes["mix"][1], mixer.nodes["mix"][0], clip_db=-2.0)
    eng.recipe["master"] |= {"target_lufs": eng.TARGET_LUFS, "inserts": chain}
    renders = tmp_path / "renders"
    checks = eng.export(None)
    assert checks["export_ok"] and (renders / "master.wav").exists()
    assert abs(checks["master_lufs"] - eng.LOUDNESS_STEPS[0]) <= 0.05

    # The same drive without the limiter is too loud and peaks over the ceiling: it must not be released.
    eng.recipe["master"]["inserts"] = chain[:1]
    (renders / "run.json").write_text('{"cold": true, "total_s": 10}')
    checks = eng.export(None)
    assert not (renders / "run.json").exists()
    assert not checks["gates"]["loudness"] and not checks["gates"]["true_peak"]
    assert (renders / "master-failed-gates.wav").exists() and not (renders / "master.wav").exists()


@pytest.mark.parametrize("loss, compensation", [(0.0, 0.0), (2.0, 2.0), (3.0, 3.0), (3.25, 3.0), (3.5, 3.0), (3.51, 0.0), (4.0, 0.0)])
def test_rebalance_caps_compensation_when_the_master_cannot_keep_it(loss, compensation):
    eng = engineer.Engineer.__new__(engineer.Engineer)
    assert eng.punch_compensation(loss) == pytest.approx(compensation)


def test_master_search_skips_crest_safe_target_with_insufficient_punch(monkeypatch):
    from types import SimpleNamespace

    eng = engineer.Engineer.__new__(engineer.Engineer)
    eng.LOUDNESS_STEPS = (-7.0, -7.5)
    eng.recipe = {"master": {}, "decisions": []}
    mixer = SimpleNamespace(nodes={"mix": ("key", None)})
    monkeypatch.setattr(eng, "rendered", lambda pool: mixer)

    def select(mixer, mix):
        kick = eng.KICK_GATE_DB - 0.1 if eng.TARGET_LUFS == -7.0 else eng.KICK_GATE_DB
        return (2.9, [], {"kick_low": 2.9}, {"kick_low": kick}, 1.0), []

    monkeypatch.setattr(eng, "master_select", select)
    monkeypatch.setattr(eng, "louder", lambda pool, candidates, base: None)
    eng.master_stage(None)
    assert eng.recipe["master"]["target_lufs"] == -7.5


def louder_engineer(monkeypatch, master):
    """An engineer whose master at (target, snare fader) is master(target, fader) -> (worst loss, punch, tone)."""
    from types import SimpleNamespace

    eng = engineer.Engineer.__new__(engineer.Engineer)
    eng.LOUDNESS_STEPS = (-7.0, -7.5, -8.0)
    eng.recipe = {"master": {}, "decisions": [], "buses": [{"name": "snare", "fader_db": 2.0}]}
    eng.static_faders = {"snare": 0.0}
    monkeypatch.setattr(eng, "rendered", lambda pool: SimpleNamespace(nodes={"mix": ("key", None)}))

    def select(mixer, mix):
        worst, punch, tone = master(eng.TARGET_LUFS, eng.bus("snare")["fader_db"])
        return (worst, [eng.TARGET_LUFS], {"kick_low": 1.0, "snare_body": worst}, {"kick_low": 11.0, "snare_body": punch}, tone), []

    monkeypatch.setattr(eng, "master_select", select)
    return eng


def test_louder_eases_the_flattened_drum_in_half_db_steps(monkeypatch):
    # Every 0.5 LU louder costs 0.3 dB of crest loss and 0.05 dB of snare body; every 0.5 dB of fader gives back
    # 0.25 dB of crest loss for 0.1 dB of body.
    def master(target, fader):
        louder, eased = (target + 8.0) / 0.5, (2.0 - fader) / 0.5
        return 2.9 + 0.3 * louder - 0.25 * eased, 10.5 - 0.05 * louder - 0.1 * eased, 9.0 - 0.05 * louder

    eng = louder_engineer(monkeypatch, master)
    eng.master_stage(None)
    # -7.0 needs 1.5 dB to get under the base's 2.9 (body 10.5 - 0.1 - 0.3 = 10.1, held within 0.5).
    assert eng.recipe["master"]["target_lufs"] == -7.0
    assert eng.bus("snare")["fader_db"] == pytest.approx(0.5)


def test_louder_never_buys_loudness_with_punch_or_tone(monkeypatch):
    def master(target, fader):
        louder, eased = (target + 8.0) / 0.5, (2.0 - fader) / 0.5
        return 2.9 + 0.3 * louder - 0.25 * eased, 10.5 - 0.4 * louder - 0.1 * eased, 9.0 + 0.1 * louder

    eng = louder_engineer(monkeypatch, master)
    eng.master_stage(None)
    assert eng.recipe["master"]["target_lufs"] == -8.0
    assert eng.bus("snare")["fader_db"] == 2.0
