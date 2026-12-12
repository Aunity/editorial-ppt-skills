"""Exercise the bundled HTML → editable PPTX → PDF example without a user template."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.util import Inches

ROOT = Path(__file__).resolve().parents[1]
DESIGN = ROOT / "skills" / "iterative-slide-deck"
EXPORT = ROOT / "skills" / "template-editable-pptx" / "scripts"


def run(script, *args):
    subprocess.run([sys.executable, "-B", str(script), *map(str, args)], check=True)


def flatten(shapes):
    for shape in shapes:
        yield shape
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from flatten(shape.shapes)


def check_example(deck):
    # These values describe this fixture, not a mandatory theme for other decks.
    pages = [list(flatten(page.shapes)) for page in Presentation(deck).slides]
    assert len(pages) == 3
    fonts, colors = set(), set()
    for page in pages:
        for shape in page:
            assert shape.shape_type != MSO_SHAPE_TYPE.PICTURE, "Unexpected rasterization"
            if not shape.has_text_frame:
                continue
            for paragraph in shape.text_frame.paragraphs:
                for run in paragraph.runs:
                    fonts.add(run.font.name)
                    colors.add(str(run.font.color.rgb))
    assert fonts == {"Noto Sans CJK SC", "Noto Serif CJK SC"}, fonts
    assert colors == {"152F3C", "BD3C21", "585858"}, colors

    bars = [shape for shape in pages[1] if shape.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE]
    assert len(bars) == 4 and len({bar.left for bar in bars}) == 1
    counts = [60, 90, 140, 210]
    assert len({bar.width / count for bar, count in zip(bars, counts)}) == 1
    assert all(str(n) in {s.text for s in pages[1] if s.has_text_frame} for n in counts)
    share = f"{counts[-1] / sum(counts):.0%}"
    assert any(s.has_text_frame and s.text == share for s in pages[0])


def main():
    qa = ROOT / "qa"
    qa.mkdir(exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix="starter-", dir=qa))
    print(f"Output: {out}", flush=True)
    public, scene = out / "public", out / "scene.json"
    run(DESIGN / "scripts" / "stage_preview.py",
        "--root", DESIGN / "assets" / "starter", "--output", public,
        "--include", "index.html", "theme.css", "viewer.js", "visits.svg")
    url = (public / "index.html").as_uri()
    urls = [arg for n in range(1, 4) for arg in ("--url", f"{url}?export#slide-{n}")]
    run(EXPORT / "capture_html.py", *urls, "--asset-root", public,
        "--output", scene, "--screenshots", out / "html")
    data = json.loads(scene.read_text(encoding="utf-8"))
    assert [page["id"] for page in data["slides"]] == ["slide-1", "slide-2", "slide-3"]

    template, deck = out / "blank.pptx", out / "starter.pptx"
    blank = Presentation()
    blank.slide_width, blank.slide_height = Inches(40 / 3), Inches(7.5)
    blank.slides.add_slide(blank.slide_layouts[6])
    blank.save(template)
    run(EXPORT / "build_pptx.py", "--template", template, "--scene", scene, "--output", deck)
    check_example(deck)
    run(EXPORT / "render_validate.py", deck, "--scene", scene, "--output-dir", out / "pptx")
    print(f"Check the HTML and Office renders side by side in {out}")


if __name__ == "__main__":
    main()
