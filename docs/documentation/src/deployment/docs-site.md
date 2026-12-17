# Building and deploying this handbook

This handbook is a Sphinx site that ships **inside the generic-dih nginx image**
and is served at **<https://generic-dih.akvotest.org/documentation>**. This
chapter explains how it is built, how it reaches that URL, and how to work on it
locally.

## Where the pieces live

```text
docs/documentation/
├── src/                     # the handbook sources (this content)
│   ├── conf.py              # Sphinx config: MyST + mermaid + rtd-theme
│   ├── index.rst            # root toctree
│   └── **/*.md              # chapters (MyST Markdown)
├── Makefile                 # SOURCEDIR = src, BUILDDIR = build
├── requirements.txt         # sphinx-rtd-theme + myst-parser + mermaid (pinned)
├── pyproject.toml           # same pins, for `uv run`
└── generate.sh              # one-shot Docker build via akvo/akvo-sphinx
```

The toolchain is pinned to **sphinx-rtd-theme 1.0.0 / Sphinx 5.x** to match the
prebuilt `akvo/akvo-sphinx` image. `myst-parser==0.18.1` and
`sphinxcontrib-mermaid==0.8.1` are the newest releases that still resolve
against that Sphinx — do not bump them without bumping the whole stack.

## Build locally

```bash
cd docs/documentation
./generate.sh                 # Docker: pip install -r requirements.txt && make html
# → build/html/index.html
```

Or with a local Python 3.10:

```bash
cd docs/documentation
pip install -r requirements.txt
make -C . html SOURCEDIR=src
```

:::{note}
The `akvo/akvo-sphinx` image ships Sphinx and the RTD theme but **not**
`myst-parser` or `sphinxcontrib-mermaid`. Every build path therefore runs
`pip install -r requirements.txt` first. If you forget, the Markdown chapters
fail to parse and the mermaid diagrams render as code blocks.
:::

## How it reaches the URL

generic-dih's public edge is its **own nginx container** (not a static
frontend), and the ingress sends **all** paths for `generic-dih.akvotest.org` to
that one `nginx` service. So path routing for `/documentation` happens *inside*
nginx, and the HTML is **baked into the nginx image** at build time. Three
pieces make that work, all in this repo:

```{mermaid}
flowchart LR
    A["CI step<br/>Build Documentation"] -->|"cp build/html →"| B["app/nginx/documentation/"]
    B -->|"COPY in Dockerfile"| C["nginx image<br/>/usr/share/nginx/html/documentation"]
    C -->|"location /documentation/"| D["https://generic-dih.akvotest.org/documentation"]
```

1. **CI** (`.github/workflows/deploy-k8s.yml`, step *Build Documentation*) runs
   the Sphinx build in the akvo-sphinx image and copies `build/html` into
   `app/nginx/documentation/` — **before** the "Docker Build Nginx" step.
2. **The nginx Dockerfile** (`app/nginx/Dockerfile`) does
   `COPY documentation /usr/share/nginx/html/documentation`. A committed
   `.gitkeep` keeps that directory present so the COPY resolves even locally;
   the built HTML itself is gitignored.
3. **The nginx config** (`app/nginx/conf.d/default.conf`) serves it:

   ```nginx
   location = /documentation { return 301 /documentation/; }
   location /documentation/ {
       alias /usr/share/nginx/html/documentation/;
       try_files $uri $uri/ $uri/index.html =404;
   }
   ```

The existing pipeline already builds, pushes and **rolls out** the
`nginx-deployment` on every push to `main`, so a docs change ships with the next
nginx rollout. **No new Kubernetes object, Service or Ingress rule is needed** —
the catch-all ingress already routes `/documentation` to the nginx service.

## Why baked-in, not a separate service

This mirrors how `akvo-mis` serves its docs: build the HTML in CI and bake it
into the web image, served by that image's nginx. It is the laziest thing that
works — no extra deployment, image, Service or Ingress path to maintain, and the
docs version with the app that produced them.

## Gotchas

- **Relative asset links.** The RTD theme emits relative `_static/…` links, so
  serving under the `/documentation/` subpath works without `html_baseurl`. If
  you ever see broken CSS, check the trailing-slash redirect is in place (a bare
  `/documentation` must 301 to `/documentation/`).
- **`SOURCEDIR`.** The Makefile points at `src`; the sources are in `src/`, not
  the Sphinx-default `source/`. Do not "fix" it back.
- **Pin discipline.** Bumping any one of the three pins usually drags in a newer
  Sphinx/docutils that the RTD 1.0.0 theme rejects. Change them together or not
  at all.

## Working on the content

- Chapters are MyST Markdown under `src/`. Add a page by creating the `.md` and
  adding it to the matching `toctree` in `src/index.rst`.
- Cross-reference other pages with `` {ref}`anchor <anchor>` `` — MyST
  resolves it and warns on a broken link at build.
- Diagrams use ```` ```{mermaid} ```` fenced blocks.
- Keep the voice of the rest of the handbook: lead with what the reader gains,
  show concrete names and numbers, cut filler.
