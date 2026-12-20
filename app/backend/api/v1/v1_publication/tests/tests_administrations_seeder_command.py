import json
import tempfile

from django.test import TestCase
from django.core.management import call_command

from api.v1.v1_publication.models import Administration


def _topojson(entries):
    return {
        "type": "Topology",
        "objects": {
            "data": {
                "type": "GeometryCollection",
                "geometries": [
                    {"type": "Polygon", "properties": p} for p in entries
                ],
            }
        },
    }


class AdministrationsSeederCommandTestCase(TestCase):
    def _seed(self, entries):
        with tempfile.NamedTemporaryFile(
            "w", suffix=".topojson", delete=False
        ) as fh:
            json.dump(_topojson(entries), fh)
            path = fh.name
        call_command("generate_administrations_seeder", "--test", file=path)

    def test_pk_equals_administration_id_even_when_table_not_empty(self):
        # Reproduces the break: an unrelated admin already occupies the
        # sequence, so an auto-assigned PK would NOT equal administration_id.
        Administration.objects.create(name="Pre-existing")
        self._seed([
            {"administration_id": 1, "name": "Naitasiri"},
            {"administration_id": 2, "name": "Namosi"},
        ])
        self.assertEqual(Administration.objects.get(pk=1).name, "Naitasiri")
        self.assertEqual(Administration.objects.get(pk=2).name, "Namosi")

    def test_rerun_updates_name_and_does_not_duplicate(self):
        self._seed([{"administration_id": 1, "name": "Old"}])
        self._seed([{"administration_id": 1, "name": "New"}])
        self.assertEqual(
            Administration.objects.filter(pk=1).count(), 1
        )
        self.assertEqual(Administration.objects.get(pk=1).name, "New")

    def test_region_and_zone_set_from_topojson_or_none_when_absent(self):
        # Mapped by the setup wizard -> copied onto the feature properties;
        # unmapped -> key absent -> column stays None.
        self._seed([
            {
                "administration_id": 1,
                "name": "Majuro",
                "region": "Ratak Chain",
                "zone": "Atoll - wet",
            },
            {"administration_id": 2, "name": "Jaluit"},
        ])
        mapped = Administration.objects.get(pk=1)
        self.assertEqual(mapped.region, "Ratak Chain")
        self.assertEqual(mapped.zone, "Atoll - wet")
        unmapped = Administration.objects.get(pk=2)
        self.assertIsNone(unmapped.region)
        self.assertIsNone(unmapped.zone)
