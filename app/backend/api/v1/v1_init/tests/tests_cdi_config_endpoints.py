import tempfile
from pathlib import Path

from django.conf import settings
from django.test.utils import override_settings
from rest_framework import status
from rest_framework.test import APITestCase


def _body(res):
    """FileResponse is streaming; join it into the full byte string."""
    return b"".join(res.streaming_content)


@override_settings(X_API_KEY="test-key")
class CdiConfigEndpointsTest(APITestCase):
    """The two HasApiKey GETs the CDI pipeline pulls at run start (CDP-6)."""

    def setUp(self):
        self.settings_url = "/api/v1/cdi/project-settings"
        self.topojson_url = "/api/v1/cdi/country-topojson"
        self.source = Path(settings.BASE_DIR) / "source"

    def test_requires_api_key(self):
        for url in (self.settings_url, self.topojson_url):
            res = self.client.get(url)
            self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    def test_project_settings_served_byte_identical(self):
        res = self.client.get(self.settings_url, HTTP_X_API_KEY="test-key")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        src = self.source / "config" / "cdi_project_settings.json"
        self.assertEqual(_body(res), src.read_bytes())

    def test_country_topojson_served_byte_identical(self):
        res = self.client.get(self.topojson_url, HTTP_X_API_KEY="test-key")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        expected = (self.source / "country.topojson").read_bytes()
        self.assertEqual(_body(res), expected)

    def test_missing_file_returns_404(self):
        # Point BASE_DIR at an empty dir so neither source file exists; the
        # pipeline relies on this non-2xx to abort instead of running stale.
        with tempfile.TemporaryDirectory() as empty:
            with override_settings(BASE_DIR=empty):
                for url in (self.settings_url, self.topojson_url):
                    res = self.client.get(url, HTTP_X_API_KEY="test-key")
                    self.assertEqual(
                        res.status_code, status.HTTP_404_NOT_FOUND
                    )
