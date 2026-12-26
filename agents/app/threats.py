"""Live threat data: which security holes do attackers really use?

KEV:  a list by CISA, a US government agency, of holes that attackers are using.
EPSS: the chance, from 0 to 1, that a hole is attacked in the next 30 days.
Both are free and need no account. Only CVE numbers are ever sent.
"""

import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from urllib.request import Request, urlopen

KEV_URL = (
    "https://raw.githubusercontent.com/cisagov/kev-data/develop/"
    "known_exploited_vulnerabilities.json"
)
EPSS_URL = "https://api.first.org/data/v1/epss?cve="
EPSS_BATCH = 50
ONE_DAY = 24 * 60 * 60  # both are updated about once a day


@dataclass
class Threats:
    attacked: set[str] = field(default_factory=set)
    chance: dict[str, float] = field(default_factory=dict)
    missing: list[str] = field(default_factory=list)  # what could not be loaded


def download(url: str) -> dict:
    request = Request(url, headers={"User-Agent": "agentic-devsecops"})
    with urlopen(request, timeout=20) as response:
        return json.load(response)


def load_attacked(cache: Path, get: Callable[[str], dict]) -> set[str]:
    file = cache / "kev.json"
    if file.exists() and time.time() - file.stat().st_mtime < ONE_DAY:
        return set(json.loads(file.read_text(encoding="utf-8")))
    attacked = {entry["cveID"] for entry in get(KEV_URL)["vulnerabilities"]}
    cache.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(sorted(attacked)), encoding="utf-8")
    return attacked


def load_chance(cves: list[str], get: Callable[[str], dict]) -> dict[str, float]:
    chance = {}
    for start in range(0, len(cves), EPSS_BATCH):
        answer = get(EPSS_URL + ",".join(cves[start : start + EPSS_BATCH]))
        chance |= {row["cve"]: float(row["epss"]) for row in answer["data"]}
    return chance


def load_threats(
    rules: set[str], cache: Path, get: Callable[[str], dict] = download
) -> Threats:
    """Never fails: without internet, `missing` says what we do not know."""
    threats = Threats()
    cves = sorted(rule for rule in rules if rule.startswith("CVE-"))
    if not cves:
        return threats
    try:
        threats.attacked = load_attacked(cache, get)
    except (OSError, ValueError, KeyError, TypeError):
        threats.missing.append("KEV")
    try:
        threats.chance = load_chance(cves, get)
    except (OSError, ValueError, KeyError, TypeError):
        threats.missing.append("EPSS")
    return threats
