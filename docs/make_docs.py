# -*- coding: utf-8 -*-
"""
Makes the documentation: the README as its home page, the reference from the
docstrings, and the map of the site the search engines read.

Usage: python docs/make_docs.py <output folder>
"""

import sys
import tomllib
from pathlib import Path

import pdoc
from pdoc.render_helpers import to_html

SITE = "https://lebenco.github.io/JsonFlexConfig/"
PAGES = ("", "json_flex_config.html")


def main(output: Path) -> None:
    """
    Writes the documentation to the folder `output`.
    """
    root = Path(__file__).resolve().parent.parent
    project = tomllib.loads((root / "pyproject.toml").read_text("utf-8"))

    pdoc.render.configure(template_directory=root / "docs" / "templates")
    pdoc.render.env.globals.update(
        site=SITE,
        description=project["project"]["description"],
        readme=to_html((root / "README.md").read_text("utf-8")))
    pdoc.pdoc("json_flex_config", output_directory=output)

    urls = "".join(f"  <url><loc>{SITE}{page}</loc></url>\n" for page in PAGES)
    (output / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{urls}</urlset>\n", "utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
