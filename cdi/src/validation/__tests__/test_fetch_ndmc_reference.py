import hashlib
import json

import pytest

from .. import fetch_ndmc_reference as f


class FakeResp:
    def __init__(self, status_code=200, content=b"", last_modified=None):
        self.status_code = status_code
        self.content = content
        self.headers = {}
        if last_modified:
            self.headers["Last-Modified"] = last_modified

    def raise_for_status(self):
        if self.status_code >= 400 and self.status_code != 404:
            raise RuntimeError(f"HTTP {self.status_code}")


class FakeSession:
    """Serves queued responses; records the URLs it was asked for."""

    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = []

    def get(self, url, timeout=None):
        self.calls.append(url)
        return self._responses.pop(0)


def test_ndmc_url():
    assert f.ndmc_url("era5_esi_1mn", 2015, 3) == (
        "https://droughtcenter.unl.edu/Outgoing/Regional_Percentiles/"
        "Southern_Africa/era5_esi_1mn/2015/era5_esi_1mn_2015-03-01.tif"
    )


def test_month_range_inclusive_with_year_rollover():
    assert f.month_range((2012, 11), (2013, 2)) == [
        (2012, 11), (2012, 12), (2013, 1), (2013, 2)
    ]
    assert f.month_range((2020, 5), (2020, 5)) == [(2020, 5)]


def test_parse_month():
    assert f.parse_month("2012-01", latest=(2026, 12)) == (2012, 1)
    assert f.parse_month("latest", latest=(2026, 12)) == (2026, 12)
    with pytest.raises(SystemExit):
        f.parse_month("2012/01", latest=(2026, 12))


def test_sha256_of_matches_hashlib():
    assert f.sha256_of(b"abc") == hashlib.sha256(b"abc").hexdigest()


def test_fetch_one_downloads_hashes_and_records(tmp_path):
    body = b"x" * 2048
    lm = "Wed, 11 Aug 2026 00:00:00 GMT"
    session = FakeSession([FakeResp(200, body, lm)])
    entry, miss = f.fetch_one(
        session, "esi", "era5_esi_1mn", 2015, 3,
        tmp_path, f.NDMC_BASE, prior={},
    )
    assert miss is None
    assert entry["sha256"] == hashlib.sha256(body).hexdigest()
    assert entry["last_modified"] == lm
    assert (tmp_path / "era5_esi_1mn_2015-03-01.tif").read_bytes() == body


def test_fetch_one_404_records_missing_not_fatal(tmp_path):
    session = FakeSession([FakeResp(404)])
    entry, miss = f.fetch_one(
        session, "spi", "chirps_spi_3mn", 2027, 1,
        tmp_path, f.NDMC_BASE, prior={},
    )
    assert entry is None
    assert miss["param"] == "spi" and miss["year"] == 2027


def test_fetch_one_rejects_oversized_content_length(tmp_path):
    resp = FakeResp(200, b"x" * 2048)
    resp.headers["Content-Length"] = str(f.MAX_DOWNLOAD_BYTES + 1)
    session = FakeSession([resp])
    with pytest.raises(SystemExit):
        f.fetch_one(
            session, "esi", "era5_esi_1mn", 2015, 3,
            tmp_path, f.NDMC_BASE, prior={},
        )
    # nothing pinned to disk
    assert not (tmp_path / "era5_esi_1mn_2015-03-01.tif").exists()


def test_fetch_one_reuses_pinned_file_without_redownload(tmp_path):
    body = b"y" * 2048
    (tmp_path / "era5_esi_1mn_2015-03-01.tif").write_bytes(body)
    # a session that explodes if .get is called — the pin must not re-download
    session = FakeSession([])
    entry, miss = f.fetch_one(
        session, "esi", "era5_esi_1mn", 2015, 3,
        tmp_path, f.NDMC_BASE, prior={},
    )
    assert session.calls == []
    assert entry["sha256"] == hashlib.sha256(body).hexdigest()


def test_fetch_reference_writes_manifest_then_reuses(tmp_path, monkeypatch):
    bodies = [FakeResp(200, b"a" * 2048), FakeResp(200, b"b" * 2048)]
    session = FakeSession(bodies)
    monkeypatch.setattr(f.requests, "Session", lambda: session)

    m1 = f.fetch_reference(
        "Eswatini", (2015, 1), (2015, 2), ["esi"], tmp_path,
    )
    assert len(m1["files"]) == 2
    assert session.calls  # fetched on first run
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert manifest["region"] == "Eswatini"

    # second run: files are pinned on disk -> no network calls
    session2 = FakeSession([])
    monkeypatch.setattr(f.requests, "Session", lambda: session2)
    m2 = f.fetch_reference(
        "Eswatini", (2015, 1), (2015, 2), ["esi"], tmp_path,
    )
    assert session2.calls == []
    assert len(m2["files"]) == 2
    assert [x["sha256"] for x in m2["files"]] == \
        [x["sha256"] for x in m1["files"]]
