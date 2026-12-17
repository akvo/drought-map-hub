"""Sphinx configuration for the Drought Intelligence Hub handbook.

Source is MyST Markdown (``.md``) with a thin ``index.rst`` root toctree.
Pinned to sphinx-rtd-theme 1.0.0 / Sphinx 5.x (see ``pyproject.toml``);
``myst-parser==0.18.1`` and ``sphinxcontrib-mermaid==0.8.1`` are the newest
releases that still resolve against that Sphinx. Install the build deps before
``make html`` (``pip install -r requirements.txt``); the akvo-sphinx image does
not ship them.
"""

# -- Project information ------------------------------------------------------

project = "Drought Intelligence Hub"
copyright = "2026, Akvo"
author = "Akvo"

# |app_name| substitution for body text (does NOT expand in headings).
rst_prolog = f".. |app_name| replace:: {project}\n"

# -- General configuration ----------------------------------------------------

extensions = [
    "myst_parser",            # write chapters in Markdown
    "sphinxcontrib.mermaid",  # ```{mermaid} ``` flow/sequence diagrams
    "sphinx_rtd_theme",
]

# MyST niceties used by the handbook: ::: fenced admonitions/figures and
# "term" definition lists. Cross-file jumps use explicit `(label)=` targets
# referenced with `[](#label)`, which resolve project-wide on this Sphinx.
myst_enable_extensions = ["colon_fence", "deflist"]
myst_heading_anchors = 3

source_suffix = {
    ".rst": "restructuredtext",
    ".md": "markdown",
}

templates_path = ["_templates"]
exclude_patterns = ["_build", "Thumbs.db", ".DS_Store"]

# -- HTML output --------------------------------------------------------------

html_theme = "sphinx_rtd_theme"
html_static_path = ["_static"]
html_css_files = ["css/custom.css"]


def setup(app):
    app.add_css_file("css/custom.css")


html_theme_options = {
    "logo_only": False,
    "prev_next_buttons_location": "bottom",
    "style_external_links": False,
    "collapse_navigation": False,
    "sticky_navigation": True,
    "navigation_depth": 3,
    "includehidden": True,
    "titles_only": False,
}
