Drought Intelligence Hub — Engineering Handbook
===============================================

A knowledge base for everyone who works on the Drought Intelligence Hub (DIH).
It starts where the project's hardest part starts: the **CDI data pipeline** in
``cdi/`` — how a month of satellite rainfall, evaporation, soil moisture and
vegetation becomes a drought map, and why we now compute it ourselves instead
of downloading it from NDMC.

Read it in order the first time. The *Concepts* part assumes no background in
drought science or GIS; later parts assume you have read it.

.. toctree::
   :maxdepth: 2
   :caption: Concepts (start here)

   concepts/01-drought-and-cdi
   concepts/02-four-inputs
   concepts/03-percentiles-and-baselines

.. toctree::
   :maxdepth: 2
   :caption: The pipeline

   pipeline/01-inhouse-vs-ndmc
   pipeline/02-pipeline-walkthrough
   pipeline/03-validation

.. toctree::
   :maxdepth: 2
   :caption: GIS & lessons

   gis/gis-for-dih
   findings/lessons-learned

.. toctree::
   :maxdepth: 2
   :caption: Reference

   reference/glossary
   reference/running-the-pipeline

.. toctree::
   :maxdepth: 2
   :caption: Operations

   deployment/docs-site
