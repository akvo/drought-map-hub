# The Drought Intelligence Hub at a glance

The Drought Intelligence Hub (DIH) is **three services that only make sense
together**. This handbook is organised around them, one part per service. This
page is the map: what each service does, how a drought map flows through all
three, and where to start reading.

## The three services

:::{list-table}
:header-rows: 1

* - Service
  - Folder
  - What it is
* - **CDI pipeline**
  - `cdi/`
  - Computes the monthly drought maps from raw satellite data (rainfall,
    evaporation, soil moisture, vegetation) → GeoTIFF rasters + per-admin
    values. **This is Part 1, and the focus of the handbook today.**
* - **Web application**
  - `app/`
  - Django REST backend + Next.js frontend + Postgres + Rundeck + a DjangoQ
    worker. Where reviewers validate and publish a map, and the public explores
    it. **Part 2 — documented next.**
* - **Spatial data infrastructure**
  - `geonode/`
  - GeoNode (run via its own compose) that stores the raster and aggregated
    vector outputs; the backend talks to it only over its HTTP API.
    **Part 3 — documented next.**
:::

## How a drought map flows through all three

```{mermaid}
flowchart LR
    R["Rundeck<br/>(monthly trigger)"] --> C["cdi/ pipeline<br/>computes the CDI"]
    C -->|"upload rasters<br/>(category cdi-raster-map)"| G["geonode/<br/>stores rasters + vectors"]
    C -->|"push per-admin values<br/>/api/v1/rasters"| A["app/ backend<br/>creates a PublicationProcess"]
    A --> V["reviewers / admins<br/>validate in the web app"]
    V --> P["published maps<br/>served to the public frontend"]
```

In words: Rundeck runs the `cdi/` pipeline monthly → outputs upload to GeoNode
and the pipeline pushes per-administration values to the backend, which creates
a publication → reviewers validate it in the web app → the public frontend
serves the published map. The pipeline can also run **GeoNode-less** (pushing
values straight to the hub), which is why GeoNode is "optional" in newer
deployments.

## How this handbook is organised

- **Part 1 · The CDI pipeline** — the complete story of `cdi/`: the concepts
  (drought, the four inputs, percentiles), the pipeline stage by stage, the GIS
  you need, and the lessons learned. Start at
  [](concepts/01-drought-and-cdi.md).
- **Part 2 · The web application** — `app/`. See [](app/index.md).
- **Part 3 · Spatial data infrastructure** — `geonode/`. See
  [](geonode/index.md).
- **Reference** — a glossary spanning all three.
- **Operations** — how this handbook itself is built and deployed.

Read Part 1 in order the first time; it assumes no background in drought science
or GIS. Parts 2 and 3 are framed now and filled next.
