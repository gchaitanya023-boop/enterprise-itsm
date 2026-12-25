from app.threats import EPSS_BATCH, KEV_URL, load_threats


def fake(calls):
    def get(url):
        calls.append(url)
        if url == KEV_URL:
            return {"vulnerabilities": [{"cveID": "CVE-2026-0001"}]}
        cves = url.split("cve=")[1].split(",")
        return {"data": [{"cve": cve, "epss": "0.250000000"} for cve in cves]}

    return get


def test_threat_data_is_loaded(tmp_path):
    calls = []
    threats = load_threats({"CVE-2026-0001", "CKV_DOCKER_3"}, tmp_path, fake(calls))
    assert threats.attacked == {"CVE-2026-0001"}
    assert threats.chance == {"CVE-2026-0001": 0.25}
    assert threats.missing == []
    assert "CKV" not in "".join(calls)


def test_the_list_from_cisa_is_kept_for_a_day(tmp_path):
    calls = []
    load_threats({"CVE-2026-0001"}, tmp_path, fake(calls))
    again = load_threats({"CVE-2026-0001"}, tmp_path, fake(calls))
    assert calls.count(KEV_URL) == 1
    assert again.attacked == {"CVE-2026-0001"}


def test_many_holes_are_asked_for_in_small_groups(tmp_path):
    calls = []
    rules = {f"CVE-2026-{number:04}" for number in range(EPSS_BATCH + 1)}
    threats = load_threats(rules, tmp_path, fake(calls))
    assert len(threats.chance) == EPSS_BATCH + 1
    assert len(calls) == 3  # one for KEV, two for EPSS


def test_no_internet_is_reported_and_not_hidden(tmp_path):
    def offline(url):
        raise OSError("no internet")

    assert load_threats({"CVE-2026-0001"}, tmp_path, offline).missing == ["KEV", "EPSS"]


def test_nothing_is_downloaded_without_a_cve(tmp_path):
    calls = []
    load_threats({"github-pat"}, tmp_path, fake(calls))
    assert calls == []
