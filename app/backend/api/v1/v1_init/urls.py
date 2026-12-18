from django.urls import re_path

from api.v1.v1_init.views import (
    health_check,
    CdiProjectSettingsView,
    CdiCountryTopojsonView,
)

urlpatterns = [
    re_path(
        r"^(?P<version>(v1))/health/check",
        health_check,
        name="health_check",
    ),
    re_path(
        r"^(?P<version>(v1))/cdi/project-settings$",
        CdiProjectSettingsView.as_view(),
        name="cdi-project-settings",
    ),
    re_path(
        r"^(?P<version>(v1))/cdi/country-topojson$",
        CdiCountryTopojsonView.as_view(),
        name="cdi-country-topojson",
    ),
]
