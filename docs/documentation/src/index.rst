Drought Intelligence Hub — Engineering Handbook
===============================================

A knowledge base for everyone who works on the Drought Intelligence Hub (DIH).
The Hub is three services — the **CDI pipeline** (``cdi/``), the **web
application** (``app/``) and the **spatial data infrastructure** (``geonode/``)
— and this handbook has one part per service.

Start with the overview, then read **Part 1 · The CDI pipeline** in order: it
assumes no background in drought science or GIS. Parts 2 and 3 are framed now
and filled next.

.. toctree::
   :maxdepth: 1
   :caption: Getting started

   overview

.. toctree::
   :maxdepth: 2
   :caption: Part 1 · The CDI pipeline (cdi/)

   concepts/01-drought-and-cdi
   concepts/02-four-inputs
   concepts/03-percentiles-and-baselines
   pipeline/01-inhouse-vs-ndmc
   pipeline/02-pipeline-walkthrough
   pipeline/03-validation
   gis/gis-for-dih
   findings/lessons-learned
   reference/running-the-pipeline

.. toctree::
   :maxdepth: 2
   :caption: Part 2 · The web application (app/)

   app/index

.. toctree::
   :maxdepth: 2
   :caption: Part 3 · Spatial data infrastructure (geonode/)

   geonode/index

.. toctree::
   :maxdepth: 1
   :caption: Reference

   reference/adjusting-cdi-weights
   reference/glossary

.. toctree::
   :maxdepth: 1
   :caption: Operations

   deployment/docs-site
