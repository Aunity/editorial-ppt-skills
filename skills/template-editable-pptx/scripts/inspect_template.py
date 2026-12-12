"""Inspect a template without modifying it or copying its assets into the skill."""
import argparse
import hashlib
import json
from pathlib import Path

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("template", type=Path)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    prs = Presentation(args.template)
    result = {"template_sha256": hashlib.sha256(args.template.read_bytes()).hexdigest(),
              "size_inches": [prs.slide_width/914400, prs.slide_height/914400],
              "layouts": [], "slides": []}
    for mi, master in enumerate(prs.slide_masters):
        for li, layout in enumerate(master.slide_layouts):
            result["layouts"].append({"master": mi, "layout": li, "name": layout.name,
                                      "placeholders": [s.name for s in layout.placeholders]})
    for i, slide in enumerate(prs.slides, 1):
        shapes = []
        for shape in slide.shapes:
            row = {"name": shape.name, "type": str(shape.shape_type),
                   "rect_inches": [round(n/914400, 4) for n in (shape.left, shape.top, shape.width, shape.height)]}
            if shape.has_text_frame:
                row["text"] = shape.text
                row["fonts"] = sorted({r.font.name or "(inherited)" for p in shape.text_frame.paragraphs for r in p.runs})
            if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                row["image_sha256"] = hashlib.sha256(shape.image.blob).hexdigest()
            shapes.append(row)
        result["slides"].append({"slide": i, "layout": slide.slide_layout.name, "shapes": shapes})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"slides": len(prs.slides), "output": str(args.output)}))


if __name__ == "__main__":
    main()
