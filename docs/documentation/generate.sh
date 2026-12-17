#!/usr/bin/env sh
# Build the handbook HTML into build/html using the pinned akvo-sphinx image.
# The image ships Sphinx + rtd-theme but NOT myst-parser/mermaid, so install
# the pinned build deps (requirements.txt) before `make html`.
docker run -it --rm -v "$(pwd):/docs" \
    akvo/akvo-sphinx:20220525.082728.594558b \
    sh -c "pip install -r requirements.txt && make html"
