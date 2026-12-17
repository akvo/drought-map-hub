# Part 3 · Spatial data infrastructure (`geonode/`)

:::{note}
**This part is framed, not yet filled.** The sections below are the planned
chapters; they are being written after Part 1 (the CDI pipeline). This page is a
real orientation to `geonode/` in the meantime.
:::

## What `geonode/` is

GeoNode is the **spatial data store** for the Hub. It holds the raster drought
maps and their aggregated vector outputs, and exposes them over an HTTP API
(backed by GeoServer for the actual tiles/layers). It runs as an **external
service with its own Docker compose** — the Hub does not embed it; the backend
only talks to it over HTTP.

In the data flow ([](../overview.md)) the `cdi/` pipeline uploads each monthly
raster to GeoNode under the category **`cdi-raster-map`**, and the web
application resolves and serves those layers when publishing.

## GeoNode is now optional

Newer deployments can run **without** a live GeoNode: the pipeline pushes each
raster's per-administration values straight to the hub (`/api/v1/rasters`), and
an admin publishes from those. GeoNode remains only as a fallback source of the
raster tiles. So "spatial data infrastructure" is a pluggable part, not a hard
dependency — a deliberate design outcome of the in-house pipeline work.

## Planned chapters

- **What GeoNode gives the Hub** — layers, the `cdi-raster-map` category,
  GeoServer tiles, and the HTTP API the backend uses.
- **Upload & ingestion** — how the pipeline's `job_03_upload_to_geonode`
  uploads a GeoTIFF, including the antimeridian (>180° origin) case.
- **Host/config gotchas** — `SITEURL` / `HTTP_HOST` / `ALLOWED_HOSTS` must
  match; an env change needs a container **recreate**, not a restart.
- **Running GeoNode-less** — when `GEONODE_URL` is unset, and how the hub
  resolves a raster by its own id instead of a GeoNode id.
- **Post-installation** — the one-off GeoServer configuration
  (`post-installation.sh`).
