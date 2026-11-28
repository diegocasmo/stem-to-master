import json
from copy import deepcopy

import pytest

import gate


def band(value, low=-20, high=-10):
    return {"value": value, "min": low, "max": high,
            "outside": min(0, value - low) + max(0, value - high)}


@pytest.fixture
def baseline():
    return {"gates": dict.fromkeys(gate.EXPORT, True), "export_ok": True,
            "punch_db": dict.fromkeys(gate.PUNCH, 5.0), gate.WIDTH: -4.0}


def test_gate_boundaries(baseline):
    after = deepcopy(baseline)
    after["punch_db"]["kick_click"] -= 1.5
    after[gate.WIDTH] -= 1.5
    distances, _, skipped, failures = gate.compare(
        baseline, after, {"63": band(-22), "125": band(-15), "31.5": band(-50)},
        {"63": band(-21), "125": band(-8.99), "31.5": band(-60)}, {"cold": True, "total_s": 99.999})
    assert distances == (2.0, 2.01)
    assert skipped == ["31.5"]
    assert not failures


@pytest.mark.parametrize("change, expected", [
    ("export", "export"), ("missing gate", "export"), ("extra gate", "export"),
    ("warm", "cold render"), ("slow", "cold render"), ("tone", "tone"),
    ("kick_low", "kick_low"), ("kick_click", "kick_click"), ("snare_body", "snare_body"),
    ("snare_crack", "snare_crack"), (gate.WIDTH, gate.WIDTH),
])
def test_each_regression_blocks(baseline, change, expected):
    after = deepcopy(baseline)
    before_bands = after_bands = {"63": band(-22)}
    run = {"cold": True, "total_s": 90}
    if change == "export":
        after["gates"]["width"] = False
    elif change == "missing gate":
        del after["gates"]["width"]
    elif change == "extra gate":
        after["gates"]["new_check"] = False
    elif change == "warm":
        run["cold"] = False
    elif change == "slow":
        run["total_s"] = 100
    elif change == "tone":
        after_bands = {"63": band(-22.02)}
    elif change == gate.WIDTH:
        after[gate.WIDTH] -= 1.51
    else:
        after["punch_db"][change] -= 1.51
    assert gate.compare(baseline, after, before_bands, after_bands, run)[-1] == [expected]


def test_crossing_signal_floor_is_scored():
    distances, skipped = gate.tone({"63": band(-39)}, {"63": band(-50)})
    assert distances == (19, 30)
    assert not skipped


@pytest.mark.parametrize("before, after", [
    ({"63": band(-50)}, {"63": band(-60)}),
    ({"63": band(-20)}, {}),
    ({"63": band(-20)}, {"63": band(-20, low=-22)}),
])
def test_invalid_tone_comparison_fails(before, after):
    with pytest.raises(ValueError):
        gate.tone(before, after)


@pytest.mark.parametrize("value", [None, float("nan")])
def test_missing_punch_is_not_a_pass(baseline, value):
    after = deepcopy(baseline)
    after["punch_db"]["snare_body"] = value
    with pytest.raises(ValueError):
        gate.compare(baseline, after, {"63": band(-20)}, {"63": band(-20)},
                     {"cold": True, "total_s": 90})



def test_no_official_is_diagnostic(tmp_path, baseline, monkeypatch, capsys):
    before, after = (tmp_path / phase / "030" for phase in ("before", "after"))
    for song in (before, after):
        renders = song / "renders"
        renders.mkdir(parents=True)
        (renders / "checks.json").write_text(json.dumps(baseline))
        (renders / "run.json").write_text(json.dumps({"cold": True, "total_s": 90}))
    monkeypatch.setattr(gate, "reference_bands", lambda song: ({"63": band(-20)}, []))
    assert gate.report(before, after)
    assert capsys.readouterr().out.count("no official") == 2
    baseline["gates"]["width"] = False
    (after / "renders" / "checks.json").write_text(json.dumps(baseline))
    assert not gate.report(before, after)
