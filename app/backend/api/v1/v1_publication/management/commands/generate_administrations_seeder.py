import json
from django.core.management.base import BaseCommand
from api.v1.v1_publication.models import Administration


class Command(BaseCommand):
    help = "Generates administrations from the country.topojson file."

    def add_arguments(self, parser):
        parser.add_argument(
            "-t", "--test", nargs="?", const=False, default=False, type=bool,
        )
        parser.add_argument(
            "-f", "--file", default="./source/country.topojson", type=str,
        )

    def handle(self, *args, **options):
        test = options.get("test")

        topojson_file_path = options.get("file")

        with open(topojson_file_path, "r") as f:
            topo_data = json.load(f)
        features = topo_data.get('objects', {}).values()
        administrations = [
            f["properties"]
            for fg in features
            for f in fg.get('geometries', [])
        ]
        for index, adm in enumerate(administrations):
            adm_id = adm.get("administration_id")
            adm_name = adm.get("name", f"Administration #{index + 1}")
            # Optional descriptive fields (zone = agrological/climatic zone);
            # set by the setup wizard's region_key/zone_key mapping. None when
            # unmapped, matching the Administration model defaults.
            adm_region = adm.get("region")
            adm_zone = adm.get("zone")
            if not adm_id or not str(adm_id).isdigit():
                Administration.objects.update_or_create(
                    name=adm_name,
                    defaults={"region": adm_region, "zone": adm_zone},
                )
            else:
                # The topojson administration_id is THE identifier every other
                # layer keys off (pipeline raster.values, the map, a
                # publication's initial/validated/suggestion values). Pin the
                # PK to it so build_rows' Administration join matches, instead
                # of letting the DB auto-assign (which only lines up by luck on
                # a fresh single-country DB).
                Administration.objects.update_or_create(
                    pk=int(adm_id),
                    defaults={
                        "name": adm_name,
                        "region": adm_region,
                        "zone": adm_zone,
                    },
                )
        if not test:
            self.stdout.write(self.style.SUCCESS(
                f"Created {len(administrations)} Administrations successfully."
            ))  # pragma: no cover
