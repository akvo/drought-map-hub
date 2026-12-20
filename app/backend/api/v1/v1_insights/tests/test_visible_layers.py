from unittest import mock

from django.test import TestCase
from django.test.utils import override_settings

from api.v1.v1_indicators.models import Indicator
from api.v1.v1_insights import map_layers
from api.v1.v1_publication.models import Administration


def _keys():
    return [layer["key"] for layer in map_layers.visible_layers()]


# Neutralise the two on-disk checks (CHIRPS rasters, topojson geometry) so each
# test drives visibility purely from the DB + module flags it sets.
@mock.patch.object(map_layers, "_topojson_exists", return_value=False)
@mock.patch.object(map_layers, "_any_monthly_chirps", return_value=False)
class VisibleLayersTest(TestCase):
    """DIH-2 D-4: a tab shows only when module-enabled AND data-available."""

    def test_core_only_is_drought_class(self, *_mocks):
        # Empty DB, no files -> only the always-on core layer.
        self.assertEqual(_keys(), ["drought-class"])

    def test_population_appears_once_seeded(self, *_mocks):
        adm = Administration.objects.create(name="A")
        Indicator.objects.create(administration=adm, population=1000)
        self.assertIn("population", _keys())

    def test_esi_never_listed(self, *_mocks):
        # esi is dropped from LAYERS and has_data("esi") is False.
        self.assertNotIn("esi", _keys())
        self.assertFalse(map_layers.has_data("esi"))

    def test_precipitation_follows_weather_module(self, _chirps, _topo):
        # CHIRPS data present, but the weather module gates the tab (OQ-B).
        _chirps.return_value = True
        with override_settings(DIH_MODULES=["weather"]):
            self.assertIn("precipitation", _keys())
        with override_settings(DIH_MODULES=[]):
            self.assertNotIn("precipitation", _keys())
