import pytest
from unittest import mock

from .. import sync_geonode_publications_job as job


@pytest.fixture(autouse=True)
def mock_env(monkeypatch):
    monkeypatch.setattr(job, "geonode_url", "http://test.geonode.com")
    monkeypatch.setattr(job, "username", "testuser")
    monkeypatch.setattr(job, "password", "secret")
    monkeypatch.setattr(job, "hub_url", "http://test.hub.com")
    monkeypatch.setattr(job, "hub_api_key", "test-key")


def resource(**overrides):
    base = {
        "pk": 42,
        "title": "CDI_202401",
        "date": "2024-01-01T00:00:00Z",
        "detail_url": "http://test.geonode.com/datasets/42",
        "embed_url": "",
        "thumbnail_url": None,
        "download_url": "http://test.geonode.com/download/42",
        "filesize": 1234,
    }
    base.update(overrides)
    return base


def test_build_payload_maps_fields_and_drops_blanks():
    payload = job.build_payload(resource(), "cdi-raster-map")
    assert payload == {
        "geonode_id": 42,
        "category": "cdi-raster-map",
        "title": "CDI_202401",
        "year_month": "2024-01-01",
        "detail_url": "http://test.geonode.com/datasets/42",
        "download_url": "http://test.geonode.com/download/42",
        "file_size": 1234,
    }


def test_build_payload_attaches_pushed_values(monkeypatch):
    """When the upload job recorded values for this raster, push them."""
    vals = [{"administration_id": 1, "value": 0.1, "category": 2}]
    monkeypatch.setattr(job, "_admin_values_cache", {"42": vals})
    payload = job.build_payload(resource(), "cdi-raster-map")
    assert payload["values"] == vals


def test_build_payload_omits_values_when_absent(monkeypatch):
    """No recorded values -> metadata-only push (no values key)."""
    monkeypatch.setattr(job, "_admin_values_cache", {})
    payload = job.build_payload(resource(pk=999), "cdi-raster-map")
    assert "values" not in payload


def test_build_payload_normalises_day_and_rejects_bad_input():
    assert job.build_payload(
        resource(date="2024-03-17"), "spi-raster-map"
    )["year_month"] == "2024-03-01"
    assert job.build_payload(resource(date=""), "spi-raster-map") is None
    assert job.build_payload(resource(title=None), "spi-raster-map") is None


def test_parse_targets_single_host_strips_trailing_slash(monkeypatch):
    monkeypatch.setattr(job, "hub_url", "https://cdie.ndrma.org.sz/")
    assert job.parse_targets() == [("https://cdie.ndrma.org.sz", "test-key")]


def test_parse_targets_pairs_comma_separated_hosts(monkeypatch):
    monkeypatch.setattr(
        job, "hub_url", "https://staging.example.org,https://prod.example.org"
    )
    monkeypatch.setattr(job, "hub_api_key", "staging-key,prod-key")
    assert job.parse_targets() == [
        ("https://staging.example.org", "staging-key"),
        ("https://prod.example.org", "prod-key"),
    ]


def test_parse_targets_refuses_count_mismatch(monkeypatch):
    """A short key list must abort, never zip one host onto another's key."""
    monkeypatch.setattr(
        job, "hub_url", "https://staging.example.org,https://prod.example.org"
    )
    monkeypatch.setattr(job, "hub_api_key", "only-one-key")
    with pytest.raises(SystemExit):
        job.parse_targets()


def test_parse_targets_empty_when_unset(monkeypatch):
    monkeypatch.setattr(job, "hub_url", None)
    assert job.parse_targets() == []
    monkeypatch.setattr(job, "hub_url", "https://prod.example.org")
    monkeypatch.setattr(job, "hub_api_key", "")
    assert job.parse_targets() == []


def test_push_publication_pushes_raster_then_geonode():
    with mock.patch("requests.post") as post:
        post.return_value = mock.Mock(status_code=201)
        target = ("http://test.hub.com", "test-key")
        assert job.push_publication({"geonode_id": 42}, target) is True
    urls = [call.args[0] for call in post.call_args_list]
    assert urls == [
        "http://test.hub.com/api/v1/rasters",
        "http://test.hub.com/api/v1/geonode/publications",
    ]
    for call in post.call_args_list:
        assert call.kwargs["headers"] == {"X-API-Key": "test-key"}
        assert call.kwargs["verify"] is True


def test_push_publication_fails_on_core_raster_error():
    """A bad key / error on the authoritative Raster push fails the push and
    does not fall through to the GeoNode cache."""
    with mock.patch("requests.post") as post:
        post.return_value = mock.Mock(status_code=403, text="Forbidden")
        target = ("http://test.hub.com", "test-key")
        assert job.push_publication({"geonode_id": 42}, target) is False
    assert post.call_count == 1


def test_push_publication_tolerates_geonode_module_off():
    """A 404 on the GeoNode cache (module off) is not a failure; the core
    Raster push still determines success."""
    with mock.patch("requests.post") as post:
        post.side_effect = [
            mock.Mock(status_code=201),
            mock.Mock(status_code=404, text="Not Found"),
        ]
        target = ("http://test.hub.com", "test-key")
        assert job.push_publication({"geonode_id": 42}, target) is True
    assert post.call_count == 2


def test_sync_category_pages_until_total_reached():
    pages = [
        {"resources": [resource(pk=i + 1) for i in range(job.PAGE_SIZE)],
         "total": job.PAGE_SIZE + 1},
        {"resources": [resource(pk=99)], "total": job.PAGE_SIZE + 1},
    ]
    targets = [("http://test.hub.com", "test-key")]
    with mock.patch.object(job, "fetch_resources", side_effect=pages) as fetch:
        with mock.patch.object(job, "push_publication", return_value=True):
            synced, failed = job.sync_category("cdi-raster-map", targets)
    assert (synced, failed) == (job.PAGE_SIZE + 1, 0)
    assert fetch.call_count == 2


def test_sync_category_pushes_each_resource_to_every_target():
    page = {"resources": [resource(pk=1), resource(pk=2)], "total": 2}
    targets = [("http://staging", "key-a"), ("http://prod", "key-b")]
    with mock.patch.object(job, "fetch_resources", return_value=page):
        with mock.patch.object(
            job, "push_publication", return_value=True
        ) as push:
            synced, failed = job.sync_category("cdi-raster-map", targets)
    assert (synced, failed) == (4, 0)
    assert [call.args[1] for call in push.call_args_list] == targets * 2


def test_sync_category_keeps_going_when_one_target_fails():
    """A dead staging host must not stop the push to production."""
    page = {"resources": [resource(pk=1)], "total": 1}
    targets = [("http://staging", "key-a"), ("http://prod", "key-b")]
    outcomes = [job.requests.exceptions.ConnectionError("down"), True]
    with mock.patch.object(job, "fetch_resources", return_value=page):
        with mock.patch.object(
            job, "push_publication", side_effect=outcomes
        ) as push:
            synced, failed = job.sync_category("cdi-raster-map", targets)
    assert (synced, failed) == (1, 1)
    assert push.call_count == 2


def test_main_skips_when_hub_not_configured(monkeypatch, capfd):
    monkeypatch.setattr(job, "hub_url", None)
    with mock.patch.object(job, "sync_category") as sync:
        job.main()
    sync.assert_not_called()
    assert "skipping portal sync" in capfd.readouterr().out


# --- GeoNode-less mode ------------------------------------------------------


def test_push_publication_skips_geonode_cache_when_disabled():
    """GeoNode-less push hits only the authoritative Raster endpoint."""
    with mock.patch("requests.post") as post:
        post.return_value = mock.Mock(status_code=201)
        target = ("http://test.hub.com", "test-key")
        assert job.push_publication(
            {"category": "cdi-raster-map", "year_month": "2024-01-01"},
            target, include_geonode_cache=False,
        ) is True
    assert post.call_count == 1
    assert post.call_args.args[0] == "http://test.hub.com/api/v1/rasters"


def test_build_local_payload_reduces_values_when_boundaries_present(monkeypatch):
    vals = [{"administration_id": 1, "value": 0.1, "category": 2}]
    monkeypatch.setattr(job.os.path, "exists", lambda p: True)
    monkeypatch.setattr(
        job, "reduce_raster_to_admin_values", lambda t, j: vals
    )
    payload = job.build_local_payload("/out/CDI_202403.tif", "cdi-raster-map")
    assert payload == {
        "category": "cdi-raster-map",
        "title": "CDI_202403",
        "year_month": "2024-03-01",
        "values": vals,
    }
    assert "geonode_id" not in payload


def test_build_local_payload_omits_values_without_boundaries(monkeypatch, capfd):
    monkeypatch.setattr(job.os.path, "exists", lambda p: False)
    payload = job.build_local_payload("/out/SPI_202403.tif", "spi-raster-map")
    assert "values" not in payload
    assert "without values" in capfd.readouterr().out


def test_build_local_payload_rejects_bad_suffix():
    assert job.build_local_payload("/out/CDI_latest.tif", "cdi-raster-map") is None


def test_sync_local_walks_geotiffs_and_pushes_without_geonode_cache(monkeypatch):
    monkeypatch.setattr(job.os.path, "isdir", lambda d: d.endswith("CDI"))
    monkeypatch.setattr(job.os, "listdir", lambda d: ["CDI_202401.tif", "x.txt"])
    monkeypatch.setattr(
        job, "build_local_payload",
        lambda path, cat: {"category": cat, "year_month": "2024-01-01"},
    )
    targets = [("http://staging", "a"), ("http://prod", "b")]
    with mock.patch.object(job, "push_publication", return_value=True) as push:
        failed = job.sync_local_to_portal(targets)
    assert failed == 0
    assert push.call_count == 2  # one .tif x two targets; .txt skipped
    for call in push.call_args_list:
        assert call.kwargs["include_geonode_cache"] is False


def test_main_uses_geonode_less_path_when_geonode_unset(monkeypatch):
    monkeypatch.setattr(job, "geonode_url", None)
    with mock.patch.object(job, "sync_local_to_portal", return_value=0) as local:
        with mock.patch.object(job, "sync_category") as category:
            job.main()
    local.assert_called_once()
    category.assert_not_called()
