"""Merge gate: uv run tools/gate.py <before songs dir> <after songs dir>."""
import argparse
import json
import math
from pathlib import Path

import soundfile

import grade
from analyze import BAND_CENTERS_HZ
from measure import profile_range

ROOT = Path(__file__).resolve().parents[1]
PUNCH = ("kick_low", "kick_click", "snare_body", "snare_crack")
WIDTH = "side_mid_500_8k_db"
EXPORT = ("loudness", "true_peak", "crest_loss", "kick_punch", "snare_punch", "width")
# Repeated cold renders of all four benchmarks gave identical octave levels to 0.01 dB.
TONE_TOL_DB = 0.01
MIN_BAND_DB = -40.0  # Under 0.01% of the loud-part power.
MAX_LOSS_DB = 1.5
MAX_SECONDS = 100


def read(path):
    return json.loads(path.read_text())


def number(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f"missing or invalid measurement: {value}")
    return value


def export_ok(checks):
    gates = checks["gates"]
    return (checks["export_ok"] is True and all(gates.get(k) is True for k in EXPORT)
            and all(v is True for v in gates.values()))


def master(song):
    path = song / "renders" / "master.wav"
    return path if path.exists() else song / "renders" / "master-failed-gates.wav"


def reference_bands(song):
    name = read(song / "recipe.json")["profile"]
    profile = read(ROOT / "profiles" / name / "profile.json")
    audio, rate = soundfile.read(master(song), dtype="float64", always_2d=True)
    found = profile_range(audio, rate, name)
    bands, skipped = {}, []
    for center in BAND_CENTERS_HZ:
        key = str(center)
        if center * math.sqrt(2) > rate / 2 or any(
                ref["bands_db"].get(key) is None for ref in profile["references"]):
            skipped.append(key)
            continue
        band = found[f"bands_db.{key}"]
        bands[key] = {k: number(band[k]) for k in ("value", "min", "max", "outside")}
    return bands, skipped


def tone(before, after):
    if before.keys() != after.keys():
        raise ValueError("different reference bands")
    distances, skipped = [0.0, 0.0], []
    for key in before:
        a, b = before[key], after[key]
        if (a["min"], a["max"]) != (b["min"], b["max"]):
            raise ValueError(f"different reference range at {key} Hz")
        if max(a["value"], b["value"]) < MIN_BAND_DB:
            skipped.append(key)
            continue
        for i, band in enumerate((a, b)):
            distances[i] += abs(band["outside"])
    if len(skipped) == len(before):
        raise ValueError("no scored tone bands")
    return tuple(round(d, 2) for d in distances), skipped


def compare(before, after, before_bands, after_bands, run):
    distances, skipped = tone(before_bands, after_bands)
    pairs = {k: (number(before["punch_db"][k]), number(after["punch_db"][k])) for k in PUNCH}
    pairs[WIDTH] = (number(before[WIDTH]), number(after[WIDTH]))
    failures = []
    if not export_ok(after):
        failures.append("export")
    if run.get("cold") is not True or not 0 < number(run["total_s"]) < MAX_SECONDS:
        failures.append("cold render")
    if round(distances[1] - distances[0], 2) > TONE_TOL_DB:
        failures.append("tone")
    failures += [k for k, (a, b) in pairs.items() if round(a - b, 2) > MAX_LOSS_DB]
    return distances, pairs, skipped, failures


def timing(song):
    path = song / "renders" / "run.json"
    return read(path) if path.exists() else {}


def official(song):
    try:
        result = grade.grade(song)
        if result.get("status") == "no official":
            return "no official"
        return f"{result['total']:.2f} / {result['excess']:.2f}"
    except Exception as error:
        return f"n/a ({error})"


def pair(a, b):
    return f"{a:.2f} -> {b:.2f}"


def report(before, after):
    a, b = (read(song / "renders" / "checks.json") for song in (before, after))
    old, new = (timing(song) for song in (before, after))
    a_bands, a_partial = reference_bands(before)
    b_bands, b_partial = reference_bands(after)
    distances, pairs, skipped, failures = compare(a, b, a_bands, b_bands, new)
    print(f"{before.name} | {'FAIL: ' + ', '.join(failures) if failures else 'PASS'}")
    rows = {"export": (export_ok(a), export_ok(b)),
            "cold seconds": (str(old.get("total_s", "n/a")), str(new["total_s"])),
            "tone distance (dB)": distances,
            **pairs,
            "official total / excess": (official(before), official(after))}
    print(f"  {'metric':24} {'before':>15} {'after':>15}")
    for key, (left, right) in rows.items():
        values = [f"{v:.2f}" if type(v) is float else str(v) for v in (left, right)]
        print(f"  {key:24} {values[0]:>15} {values[1]:>15}")
    print(f"  after cache cold: {new.get('cold')}")
    print("  octave gaps: " + " | ".join(
        f"{k}: {pair(a_bands[k]['outside'], b_bands[k]['outside'])}" for k in a_bands))
    print(f"  low signal (not scored): {', '.join(skipped) or 'none'}; "
          f"partial/no reference range: {', '.join(sorted(set(a_partial + b_partial))) or 'none'}")
    return not failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    songs = sorted(p.parent.name for p in (ROOT / "songs").glob("*/notes.json"))
    passed = bool(songs)
    for name in songs:
        try:
            passed = report(args.before / name, args.after / name) and passed
        except (OSError, KeyError, ValueError, TypeError, SystemExit) as error:
            print(f"{name} | FAIL: {error}")
            passed = False
    print("PASS" if passed else "FAIL")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
