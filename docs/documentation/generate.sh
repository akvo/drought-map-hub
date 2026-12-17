#!/usr/bin/env sh
# Build the handbook HTML into build/html using the pinned akvo-sphinx image.
# The image ships Sphinx + rtd-theme but NOT myst-parser/mermaid, so install
# the pinned build deps (requirements.txt) before `make html`.
docker run -it --rm -v "$(pwd):/docs" \
    akvo/akvo-sphinx:20220525.082728.594558b@sha256:ac3429b254a52dcf7257348707bc0dbc22ea78bdd46d783f3af33b9dd5e3dbc8 \
    sh -c "pip install -r requirements.txt && make html"
