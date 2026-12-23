import platform
import tomllib
from pathlib import Path


def test_python_is_the_one_pinned_in_mise():
    mise = tomllib.loads((Path(__file__).resolve().parents[1] / "mise.toml").read_text())
    assert platform.python_version() == mise["tools"]["python"]
