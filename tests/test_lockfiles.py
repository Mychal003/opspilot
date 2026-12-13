"""pylock.toml (read by SonarQube dependency analysis) must match requirements.txt (installed
by the Dockerfile), so what is scanned is exactly what is shipped."""

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", re.sub(r"\[.*\]", "", name)).lower()


def test_pylock_matches_requirements_txt():
    pylock = tomllib.loads((ROOT / "pylock.toml").read_text(encoding="utf-8"))
    locked = {_norm(p["name"]): p["version"] for p in pylock["packages"]}
    pinned = {_norm(m.group(1)): m.group(2) for m in re.finditer(
        r"^([A-Za-z0-9_.\-\[\],]+)==([^\s;\\]+)",
        (ROOT / "requirements.txt").read_text(encoding="utf-8"), re.M)}
    assert pinned, "no pinned packages found in requirements.txt"
    assert locked == pinned, (
        "pylock.toml and requirements.txt differ - regenerate both (see CLAUDE.md)")
