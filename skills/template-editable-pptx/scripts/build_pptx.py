"""Build an editable deck scene into a separate copy of a supplied template."""
import argparse
import copy
import hashlib
import io
import json
from pathlib import Path

from lxml import etree
from PIL import Image
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.oxml.ns import qn

import native_svg as native


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def flatten(shapes):
    for s in shapes:
        yield s
        if s.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from flatten(s.shapes)


def copy_brand_shape(source, slide):
    if source.shape_type == MSO_SHAPE_TYPE.PICTURE:
        new = slide.shapes.add_picture(io.BytesIO(source.image.blob), source.left, source.top, source.width, source.height)
        embed = new._element.blipFill.blip.get(qn("r:embed"))
        clone = copy.deepcopy(source._element)
        clone.blipFill.blip.set(qn("r:embed"), embed)
        clone.nvPicPr.cNvPr.set("id", str(new.shape_id))
        new._element.getparent().replace(new._element, clone)
        return
    if source.shape_type not in (MSO_SHAPE_TYPE.AUTO_SHAPE, MSO_SHAPE_TYPE.TEXT_BOX, MSO_SHAPE_TYPE.FREEFORM, MSO_SHAPE_TYPE.LINE):
        raise ValueError("Retained branding supports pictures and simple shapes/text, not charts or groups.")
    clone = copy.deepcopy(source._element)
    if any(k.startswith("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}") for e in clone.iter() for k in e.attrib):
        raise ValueError("Retained shape has relationships; rebuild or copy those explicitly.")
    clone.find(".//" + qn("p:cNvPr")).set("id", str(slide.shapes._next_shape_id))
    slide.shapes._spTree.insert_element_before(clone, "p:extLst")


def asset_path(root, src):
    p = (root / src).resolve()
    if not p.is_relative_to(root) or not p.is_file():
        raise ValueError("Asset must be a regular file under asset_root: " + str(src))
    return p


def add_box(shapes, item):
    x, y, w, h = [item[k] for k in ("x", "y", "w", "h")]
    borders = item.get("borders", [])
    if any(b.get("style", "solid") != "solid" for b in borders):
        raise ValueError("Only solid CSS borders are supported.")
    common = len(borders) == 4 and len({(b["color"], b["width"]) for b in borders}) == 1
    fill, radius = item.get("fill", "none"), item.get("radius", 0)
    if native.color(fill)[1] or common:
        props = {"fill": fill, "name": item.get("name", "Container")}
        if common:
            props.update(stroke=borders[0]["color"], width=borders[0]["width"])
        if radius >= min(w, h)/2 and abs(w-h) < 1:
            native.ellipse(shapes, x, y, w, h, **props)
        else:
            native.rect(shapes, x, y, w, h, radius=radius, **props)
    if not common:
        for b in borders:
            a, z = {"Top": [(x,y),(x+w,y)], "Bottom": [(x,y+h),(x+w,y+h)],
                    "Left": [(x,y),(x,y+h)], "Right": [(x+w,y),(x+w,y+h)]}[b["side"]]
            native.path_shape(shapes, f"M{a[0]} {a[1]}L{z[0]} {z[1]}", fill="none",
                              stroke=b["color"], width=b["width"], name="Border · "+item.get("name",""))


def add_item(shapes, item, root, converter, assets):
    typ = item["type"]
    name = item.get("name", typ)
    if typ == "group":
        group = shapes.add_group_shape()
        native.name_shape(group, name, item.get("alt"))
        for child in item["items"]:
            add_item(group.shapes, child, root, converter, assets)
        return
    x, y, w, h = [float(item[k]) for k in ("x", "y", "w", "h")]
    if w <= 0 or h <= 0:
        raise ValueError("Scene items need positive width and height: " + name)
    if typ == "text":
        rotation = item.get("rotation", 0)
        if abs(rotation) == 90:
            x,y,w,h = x+w/2-h/2,y+h/2-w/2,h,w
        spacing = item.get("letterSpacing", "normal")
        spacing = 0 if spacing == "normal" else float(str(spacing).removesuffix("px"))
        weight = item.get("fontWeight", 400)
        bold = item.get("bold", weight == "bold" or (str(weight).isdigit() and int(weight) >= 550))
        native.textbox(shapes, item["text"], x,y,w,h, size=item.get("fontSize", 20),
                       fill=item.get("color","#20364b"), bold=bold, align=item.get("align","left"),
                       spacing=spacing, rotation=rotation, name=name, font=item.get("font"))
    elif typ == "box":
        add_box(shapes, item)
    elif typ in ("rect", "ellipse"):
        fn = native.rect if typ == "rect" else native.ellipse
        kwargs = {"radius": item.get("radius",0)} if typ == "rect" else {}
        fn(shapes,x,y,w,h,fill=item.get("fill","none"),stroke=item.get("stroke","none"),
           width=item.get("lineWidth",1),name=name,**kwargs)
    elif typ == "svg":
        converter.add(shapes,item["svg"],x,y,w,h,name=name,text_is_xml=True)
    elif typ == "image":
        path = asset_path(root,item["src"])
        assets[str(path.relative_to(root))] = sha(path)
        if path.suffix.lower() == ".svg":
            converter.add(shapes,path,x,y,w,h,name=name)
        else:
            fit = item.get("fit","contain")
            if fit not in ("contain","fill"):
                raise ValueError("Image cropping must be explicit; supported fit: contain/fill.")
            if fit == "contain":
                with Image.open(path) as im:
                    iw,ih=im.size
                scale=min(w/iw,h/ih);nw,nh=iw*scale,ih*scale
                x,y,w,h=x+(w-nw)/2,y+(h-nh)/2,nw,nh
            picture=shapes.add_picture(str(path),native.emu(x),native.emu(y),native.emu(w),native.emu(h))
            native.name_shape(picture,name,item.get("alt"))
    else:
        raise ValueError("Unsupported scene item: "+typ)


def build(scene_file, template, output, overwrite=False):
    scene_file,template,output=scene_file.resolve(),template.resolve(),output.absolute()
    if output.resolve() == template:
        raise ValueError("Output must not overwrite the template.")
    if output.exists() and not overwrite:
        raise ValueError("Output exists; use a new path or --overwrite for an authorized revision.")
    scene=json.loads(scene_file.read_text())
    if scene.get("format")!="editable-deck-scene/v1" or not scene.get("slides"):
        raise ValueError("Expected a nonempty editable-deck-scene/v1.")
    if any(s.get("warnings") for s in scene["slides"]):
        raise ValueError("Resolve capture warnings in the scene before exporting.")
    root=(scene_file.parent/scene.get("asset_root",".")).resolve()
    prs=Presentation(template)
    canvas=scene["canvas"];cw,ch=canvas["width"],canvas["height"]
    if abs(cw/ch-prs.slide_width/prs.slide_height)>.001:
        raise ValueError("Scene and template aspect ratios differ; adapt layout explicitly.")
    native.configure(prs.slide_width/cw,scene.get("font","Arial"))
    settings=scene.get("template",{})
    base=prs.slides[settings.get("base_slide",1)-1]
    names=settings.get("keep_shapes",[])
    keep=[]
    for name in names:
        hits=[s for s in base.shapes if s.name==name]
        if len(hits)!=1: raise ValueError("Branding shape name must match once: "+name)
        keep.append(hits[0])
    background=base._element.cSld.find(qn("p:bg"))
    if background is not None and any(k.startswith("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}") for e in background.iter() for k in e.attrib):
        raise ValueError("Template image background needs explicit relationship handling.")
    layout=base.slide_layout
    for node in list(prs.slides._sldIdLst):
        prs.part.drop_rel(node.rId);prs.slides._sldIdLst.remove(node)
    for node in list(prs._element.iter()):
        if etree.QName(node).localname in ("custShowLst","sectionLst"):
            node.getparent().remove(node)
    converter=native.NativeSVG();assets={}
    for page in scene["slides"]:
        slide=prs.slides.add_slide(layout)
        for shape in list(slide.shapes):
            shape._element.getparent().remove(shape._element)
        if background is not None:
            slide._element.cSld.insert(0,copy.deepcopy(background))
        for shape in keep:
            copy_brand_shape(shape,slide)
        for item in page["items"]:
            add_item(slide.shapes,item,root,converter,assets)
        if page.get("notes"):
            slide.notes_slide.notes_text_frame.text=page["notes"]
    prs.core_properties.title=scene.get("title","Editable presentation")
    # A new deck should not inherit template-specific author/comments.
    prs.core_properties.author=scene.get("author","")
    prs.core_properties.subject=scene.get("subject","")
    prs.core_properties.comments=""
    output.parent.mkdir(parents=True,exist_ok=True)
    temporary=output.with_name("."+output.name+".building")
    try:
        prs.save(temporary);temporary.replace(output)
    finally:
        if temporary.exists(): temporary.unlink()
    stats=[]
    for i,s in enumerate(prs.slides,1):
        flat=list(flatten(s.shapes))
        stats.append({"slide":i,"text_boxes":sum(x.has_text_frame and bool(x.text.strip()) for x in flat),
                      "pictures":sum(x.shape_type==MSO_SHAPE_TYPE.PICTURE for x in flat),
                      "groups":sum(x.shape_type==MSO_SHAPE_TYPE.GROUP for x in flat),"objects":len(flat)})
    result={"format":"editable-deck-build/v1","template_sha256":sha(template),"scene_sha256":sha(scene_file),
            "output_sha256":sha(output),"slides":stats,"assets":assets,"font":scene.get("font","Arial"),
            "canvas":canvas,"svg_conversions":len(converter.conversions)}
    output.with_suffix(".manifest.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    return result


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--scene",type=Path,required=True)
    ap.add_argument("--template",type=Path,required=True)
    ap.add_argument("--output",type=Path,required=True)
    ap.add_argument("--overwrite",action="store_true")
    a=ap.parse_args()
    print(json.dumps(build(a.scene,a.template,a.output,a.overwrite),ensure_ascii=False))


if __name__=="__main__":
    main()
