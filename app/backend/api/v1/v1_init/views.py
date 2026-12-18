from pathlib import Path

from django.conf import settings
from django.http import FileResponse
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema
from drf_spectacular.types import OpenApiTypes

from utils.custom_permissions import HasApiKey
from utils.default_serializers import DefaultResponseSerializer


@extend_schema(
    description="Use to check System health",
    tags=["Dev"],
    responses=DefaultResponseSerializer,
)
@api_view(["GET"])
def health_check(request, version):
    return Response(  # pragma: no cover
        {"message": "OK"},
        status=status.HTTP_200_OK
    )


def _serve_source_file(relative_path):
    """Return a source file byte-for-byte, or 404 if it is not there.

    The CDI pipeline pulls these over HTTP in a split (k8s hub + separate CDI
    VM) deploy, where ``post-installation.sh``'s filesystem copy cannot run
    (CDP-6 D-4). Byte-identical so the pipeline gets the exact file it expects.
    """
    path = Path(settings.BASE_DIR) / "source" / relative_path
    if not path.is_file():
        return Response(
            {"message": f"{relative_path} not found"},
            status=status.HTTP_404_NOT_FOUND,
        )
    return FileResponse(open(path, "rb"), content_type="application/json")


class CdiProjectSettingsView(APIView):
    """Serve ``cdi_project_settings.json`` to the CDI pipeline (CDP-6 D-4).

    Key-only (HasApiKey), the same key the pipeline already holds as
    ``DROUGHTMAP_HUB_API_KEY`` for the geonode push. The standalone precursor
    to MT-11 11a ``/pipeline/tenants`` (standalone = the ``default`` tenant).
    """

    authentication_classes = []
    permission_classes = [HasApiKey]

    @extend_schema(
        summary="CDI project settings (pipeline bootstrap config)",
        tags=["Pipeline"],
        auth=[{"ApiKeyAuth": []}],
        responses={200: OpenApiTypes.BINARY, 404: DefaultResponseSerializer},
    )
    def get(self, request, version):
        return _serve_source_file("config/cdi_project_settings.json")


class CdiCountryTopojsonView(APIView):
    """Serve ``country.topojson`` (boundaries) to the CDI pipeline (CDP-6 D-4).

    Key-only (HasApiKey). ``admin_values.py`` also consumes the boundaries, so
    the pipeline can fetch only this file.
    """

    authentication_classes = []
    permission_classes = [HasApiKey]

    @extend_schema(
        summary="Country boundaries TopoJSON (pipeline bootstrap)",
        tags=["Pipeline"],
        auth=[{"ApiKeyAuth": []}],
        responses={200: OpenApiTypes.BINARY, 404: DefaultResponseSerializer},
    )
    def get(self, request, version):
        return _serve_source_file("country.topojson")
