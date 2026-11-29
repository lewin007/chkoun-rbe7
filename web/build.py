"""Inline web/src/* into one self-contained page: docs/index.html (GitHub Pages)."""
from pathlib import Path

here = Path(__file__).parent
src = here / "src"
html = (src / "index.template.html").read_text()
for marker, name in [("/*STYLE*/", "style.css"), ("/*ENGINE*/", "engine.js"), ("/*VISION*/", "vision.js"),
                     ("/*SYNTH*/", "synth.js"), ("/*UI*/", "ui.js")]:
    html = html.replace(marker, (src / name).read_text())
out = here.parent / "docs" / "index.html"
out.write_text(html)
print(f"wrote {out} ({len(html) / 1024:.0f} KB)")
