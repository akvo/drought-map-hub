# Part 2 · The web application (`app/`)

:::{note}
**This part is framed, not yet filled.** The sections below are the planned
chapters; they are being written after Part 1 (the CDI pipeline). This page is a
real orientation to `app/` in the meantime.
:::

## What `app/` is

The web application is where a computed drought map becomes a **published,
reviewed, public** map. It is a stack of five services:

- **Backend** — Django 4.2 + Django REST Framework (Python), JWT auth. API docs
  at `/api/docs/`.
- **Frontend** — Next.js 14 (App Router) + React, Leaflet maps, Ant Design.
- **Postgres** — the application database (schema `dmh_app`).
- **Rundeck** — triggers and tracks the `cdi/` pipeline runs.
- **Worker** — a DjangoQ process for background jobs (map downloads,
  automation monitoring).

It is the middle of the data flow in [](../overview.md): the pipeline pushes
per-administration values here, the backend creates a `PublicationProcess`,
reviewers validate it, and the public frontend serves what they publish.

## How it connects to the other services

- **From `cdi/`** — the pipeline calls `/api/v1/rasters` with per-admin values
  (see [](../pipeline/02-pipeline-walkthrough.md)); Rundeck is what launches the
  pipeline.
- **To `geonode/`** — the backend reaches GeoNode only over its HTTP API, to
  resolve and serve rasters (optional; see [](../geonode/index.md)).

## Planned chapters

- **Architecture** — the DRF app layout (`api/v1/*`: `v1_init`, `v1_users`,
  `v1_publication`, `v1_jobs`, `v1_rundeck`, `v1_setup`), the custom
  `SystemUser` model, and JWT auth.
- **Roles & abilities** — the seeded roles and the CASL mirror on the frontend.
- **The publication workflow** — `v1_publication`: review → validate → publish,
  and the D-class map a reviewer sees.
- **The setup wizard** — first-run instance setup and the generated frontend
  config (country boundaries as TopoJSON).
- **The frontend** — App Router routes (`publications/`, `reviews/`, `browse/`,
  `compare/`, `iframe/`), Leaflet map rendering, middleware/session.
- **Running & testing** — the Docker compose stacks and the containerised test
  suite.
