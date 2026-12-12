"""Convert a deliberately limited SVG subset to native DrawingML shapes."""
from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np
from fontTools.pens.recordingPen import RecordingPen
from fontTools.svgLib.path import parse_path
from lxml import etree
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_AUTO_SHAPE_TYPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Pt

EMU_PER_PX = 7620
FONT_FAMILY = "Arial"

def configure(emu_per_unit, font_family="Arial"):
    global EMU_PER_PX, FONT_FAMILY
    if emu_per_unit <= 0:
        raise ValueError("Coordinate scale must be positive")
    EMU_PER_PX = float(emu_per_unit)
    FONT_FAMILY = font_family
SVG_NS = "http://www.w3.org/2000/svg"
XLINK = "{http://www.w3.org/1999/xlink}href"


def emu(n):
    return round(float(n) * EMU_PER_PX)


def color(value):
    """Return RGB string plus alpha; supported CSS/SVG colors."""
    if value is None or value in ("none", "transparent"):
        return None, 0.0
    value = value.strip()
    if value.startswith("#"):
        h = value[1:]
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        return h[:6].upper(), (int(h[6:8], 16) / 255 if len(h) == 8 else 1.0)
    if value.startswith("rgb"):
        v = [float(x) for x in re.findall(r"[\d.]+", value)]
        return "".join(f"{round(x):02X}" for x in v[:3]), (v[3] if len(v) > 3 else 1.0)
    names = {"white": "FFFFFF", "black": "000000"}
    if value.lower() in names:
        return names[value.lower()], 1.0
    raise ValueError(f"Unsupported color: {value}")


def alpha_fill(clr, opacity):
    if opacity < 0.9999:
        el = OxmlElement("a:alpha")
        el.set("val", str(round(max(0, opacity) * 100000)))
        clr.append(el)


def style_shape(shape, fill="none", stroke="none", width=1, opacity=1.0,
                fill_opacity=1.0, stroke_opacity=1.0, dash=None, cap="round",
                arrow=False):
    rgb, a = color(fill)
    if rgb:
        shape.fill.solid()
        shape.fill.fore_color.rgb = RGBColor.from_string(rgb)
        alpha_fill(shape.fill._xPr.solidFill[0], a * opacity * fill_opacity)
    else:
        shape.fill.background()
    rgb, a = color(stroke)
    if rgb and width > 0:
        shape.line.color.rgb = RGBColor.from_string(rgb)
        shape.line.width = Pt(width * EMU_PER_PX / 12700)
        ln = shape.line._get_or_add_ln()
        ln.set("cap", "rnd" if cap == "round" else "flat")
        for tag in ("a:round", "a:bevel", "a:miter"):
            for old in ln.findall(tag, ln.nsmap):
                ln.remove(old)
        alpha_fill(ln.solidFill[0], a * opacity * stroke_opacity)
        if dash and dash != "none":
            vals = [float(x) for x in re.findall(r"[\d.]+", dash)]
            if len(vals) % 2:
                vals *= 2
            custom = OxmlElement("a:custDash")
            for d, gap in zip(vals[::2], vals[1::2]):
                ds = OxmlElement("a:ds")
                ds.set("d", str(round(d / width * 100000)))
                ds.set("sp", str(round(gap / width * 100000)))
                custom.append(ds)
            ln.append(custom)
        # DrawingML order is fill, dash, join, arrow endings.
        ln.append(OxmlElement("a:round"))
        if arrow:
            end = OxmlElement("a:tailEnd")
            for k, v in {"type": "triangle", "w": "med", "len": "med"}.items():
                end.set(k, v)
            ln.append(end)
    else:
        shape.line.fill.background()
    # Prevent inherited theme effects on freeform primitives.
    sppr = shape._element.spPr
    effects = OxmlElement("a:effectLst")
    sppr.append(effects)
    for ref in shape._element.findall("./p:style/a:effectRef", shape._element.nsmap):
        ref.set("idx", "0")
    return shape


def name_shape(shape, name, description=None):
    shape.name = str(name)[:240]
    cn = shape._element.find(".//{http://schemas.openxmlformats.org/presentationml/2006/main}cNvPr")
    if cn is not None and description:
        cn.set("descr", description)
    return shape


def textbox(shapes, text, x, y, w, h, size=16, fill="#23445e", bold=False,
            align="left", spacing=0, rotation=0, name=None, valign="middle", font=None):
    family = font or FONT_FAMILY
    shape = shapes.add_textbox(emu(x), emu(y), emu(max(w, 1)), emu(max(h, 1)))
    name_shape(shape, name or ("Text · " + text.strip().replace("\n", " ")[:70]))
    tf = shape.text_frame
    tf.clear()
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.word_wrap = False
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE if valign == "middle" else MSO_ANCHOR.TOP
    for i, line in enumerate(text.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}[align]
        p.space_before = p.space_after = Pt(0)
        p.line_spacing = 1.0
        run = p.add_run()
        run.text = line
        run.font.name = family
        run.font.size = Pt(size * EMU_PER_PX / 12700)
        run.font.bold = bold
        rgb, _ = color(fill)
        run.font.color.rgb = RGBColor.from_string(rgb or "23445E")
        rpr = run._r.get_or_add_rPr()
        rpr.set("lang", "en-US")
        rpr.set("spc", str(round(float(spacing) * EMU_PER_PX / 12700 * 100)))
        ea = OxmlElement("a:ea")
        ea.set("typeface", family)
        rpr.append(ea)
    shape.rotation = rotation % 360
    return shape


def rect(shapes, x, y, w, h, fill="none", stroke="none", width=1,
         radius=0, name="Rectangle", **kwargs):
    typ = MSO_AUTO_SHAPE_TYPE.ROUNDED_RECTANGLE if radius else MSO_AUTO_SHAPE_TYPE.RECTANGLE
    shape = shapes.add_shape(typ, emu(x), emu(y), emu(w), emu(h))
    if radius:
        shape.adjustments[0] = min(.5, radius / min(w, h))
    name_shape(shape, name)
    return style_shape(shape, fill, stroke, width, **kwargs)


def ellipse(shapes, x, y, w, h, fill="none", stroke="none", width=1,
            name="Circle", **kwargs):
    shape = shapes.add_shape(MSO_AUTO_SHAPE_TYPE.OVAL, emu(x), emu(y), emu(w), emu(h))
    name_shape(shape, name)
    return style_shape(shape, fill, stroke, width, **kwargs)


def transform_matrix(text):
    result = np.eye(3)
    for op, args in re.findall(r"(\w+)\s*\(([^)]*)\)", text or ""):
        values = [float(x) for x in re.findall(r"[-+]?(?:\d*\.?\d+)(?:[eE][-+]?\d+)?", args)]
        m = np.eye(3)
        if op == "translate":
            m[0, 2], m[1, 2] = values[0], values[1] if len(values) > 1 else 0
        elif op == "scale":
            m[0, 0], m[1, 1] = values[0], values[1] if len(values) > 1 else values[0]
        elif op == "matrix":
            a, b, c, d, e, f = values
            m = np.array([[a, c, e], [b, d, f], [0, 0, 1]])
        elif op == "rotate":
            r = math.radians(values[0])
            m[:2, :2] = [[math.cos(r), -math.sin(r)], [math.sin(r), math.cos(r)]]
            if len(values) == 3:
                cx, cy = values[1:]
                m = transform_matrix(f"translate({cx} {cy})") @ m @ transform_matrix(f"translate({-cx} {-cy})")
        else:
            raise ValueError(f"Unsupported SVG transform {op}")
        result = result @ m
    return result


def point(matrix, p):
    return tuple((matrix @ np.array([p[0], p[1], 1]))[:2])


def freeform(shapes, commands, matrix=None, name="Editable path", **style):
    matrix = np.eye(3) if matrix is None else matrix
    commands = [(cmd, tuple(point(matrix, p) for p in pts)) for cmd, pts in commands]
    pts = [p for _, ps in commands for p in ps]
    if not pts:
        return None
    minx = min(p[0] for p in pts)
    miny = min(p[1] for p in pts)
    w = max(max(p[0] for p in pts) - minx, .01)
    h = max(max(p[1] for p in pts) - miny, .01)
    shape = shapes.add_shape(MSO_AUTO_SHAPE_TYPE.RECTANGLE, emu(minx), emu(miny), emu(w), emu(h))
    sppr = shape._element.spPr
    geom = sppr.find("{http://schemas.openxmlformats.org/drawingml/2006/main}prstGeom")
    sppr.remove(geom)
    custom = OxmlElement("a:custGeom")
    for tag in ("avLst", "gdLst", "ahLst", "cxnLst"):
        custom.append(OxmlElement("a:" + tag))
    bound = OxmlElement("a:rect")
    for k, v in {"l": "l", "t": "t", "r": "r", "b": "b"}.items():
        bound.set(k, v)
    custom.append(bound)
    path_list = OxmlElement("a:pathLst")
    path = OxmlElement("a:path")
    path.set("w", str(emu(w)))
    path.set("h", str(emu(h)))
    for command, pts in commands:
        if command == "endPath":
            continue
        tags = {"moveTo": "moveTo", "lineTo": "lnTo", "curveTo": "cubicBezTo",
                "qCurveTo": "quadBezTo", "closePath": "close"}
        el = OxmlElement("a:" + tags[command])
        for px, py in pts:
            p = OxmlElement("a:pt")
            p.set("x", str(emu(px - minx)))
            p.set("y", str(emu(py - miny)))
            el.append(p)
        path.append(el)
    path_list.append(path)
    custom.append(path_list)
    sppr.insert(1, custom)
    name_shape(shape, name)
    return style_shape(shape, **style)


def path_shape(shapes, d, matrix=None, name="Editable path", **style):
    pen = RecordingPen()
    parse_path(d, pen)
    return freeform(shapes, pen.value, matrix, name, **style)


class NativeSVG:
    """Native SVG subset converter, preserving explicitly named source groups."""
    def __init__(self):
        self.conversions = []
        self.unsupported = []

    def add(self, shapes, source, x, y, w, h, name, text_is_xml=False):
        if text_is_xml:
            root = etree.fromstring(source.encode())
        else:
            root = etree.parse(str(source)).getroot()
        self._preflight(root)
        vb = [float(v) for v in root.get("viewBox", "").split()]
        if not vb:
            vb = [0, 0, float(root.get("width")), float(root.get("height"))]
        s = min(w / vb[2], h / vb[3])
        dx, dy = x + (w - vb[2] * s) / 2 - vb[0] * s, y + (h - vb[3] * s) / 2 - vb[1] * s
        mat = np.array([[s, 0, dx], [0, s, dy], [0, 0, 1]])
        defs = {e.get("id"): e for e in root.iter() if isinstance(e.tag, str) and e.get("id")}
        group = shapes.add_group_shape()
        description = root.find(f"{{{SVG_NS}}}desc")
        name_shape(group, name, description.text if description is not None else None)
        self._walk(root, group.shapes, {}, mat, defs, name)
        self.conversions.append({"name": name, "shapes": len(group.shapes), "source": str(source) if not text_is_xml else "inline SVG"})
        return group

    @staticmethod
    def _preflight(root):
        """Fail before conversion when unsupported effects would change appearance."""
        for node in root.iter():
            if not isinstance(node.tag, str):
                continue
            tag = etree.QName(node).localname
            if tag in ("filter", "mask", "image", "foreignObject", "tspan", "textPath", "pattern", "radialGradient", "symbol"):
                raise ValueError(f"Unsupported SVG {tag}; rebuild this element explicitly.")
            style = dict(node.attrib)
            style.update({k.strip(): v.strip() for k, v in re.findall(r"([^:;]+):([^;]+)", node.get("style", ""))})
            for prop in ("clip-path", "filter", "mask", "vector-effect"):
                if style.get(prop, "none") != "none":
                    raise ValueError(f"Unsupported SVG {prop}; provide bounded native geometry.")
            if tag == "style" and (node.text or "").strip():
                raise ValueError("SVG stylesheets must be resolved to inline attributes first.")
            if tag == "g" and float(style.get("opacity", 1)) != 1:
                raise ValueError("Group compositing opacity requires explicit reconstruction.")
            if tag == "text" and (node.get("dx") or node.get("dy") or node.get("rotate")):
                raise ValueError("SVG text offsets/rotation are outside the supported subset.")
            if node.get("id", "").startswith("text_") and not node.findall(".//{http://www.w3.org/2000/svg}text") and node.findall(".//{http://www.w3.org/2000/svg}use"):
                raise ValueError("Outlined text detected; re-export SVG with editable text.")
            matrix = transform_matrix(node.get("transform"))
            if abs(matrix[0, 1]) > 1e-9 or abs(matrix[1, 0]) > 1e-9 or matrix[0, 0] <= 0 or abs(matrix[0, 0] - matrix[1, 1]) > 1e-9:
                raise ValueError("SVG transforms must be translation and positive uniform scale.")
            if tag == "linearGradient" and any(k in node.attrib for k in ("gradientTransform", "x1", "x2", "y1", "y2", "spreadMethod")):
                raise ValueError("Only a default horizontal linear gradient is supported.")
            if tag == "stop" and "stop-color" not in node.attrib:
                raise ValueError("Gradient stop-color must be explicit.")
            if tag == "marker":
                children = [n for n in node if isinstance(n.tag, str)]
                if len(children) != 1 or etree.QName(children[0]).localname != "path":
                    raise ValueError("Only simple triangle arrowheads are supported.")
                pen = RecordingPen()
                parse_path(children[0].get("d", ""), pen)
                operations = list(pen.value)
                if len(operations) == 5 and operations[-2][0] == "lineTo" and operations[-2][1] == operations[0][1]:
                    operations.pop(-2)
                if [op for op, _ in operations] != ["moveTo", "lineTo", "lineTo", "closePath"]:
                    raise ValueError("Only triangle arrowheads are supported.")

    def _walk(self, node, shapes, inherited, matrix, defs, context):
        if not isinstance(node.tag, str):
            return
        tag = etree.QName(node).localname
        if tag in ("defs", "metadata", "desc", "title", "style", "clipPath", "marker"):
            return
        css = dict(inherited)
        css.update(node.attrib)
        css.update({k.strip(): v.strip() for k, v in re.findall(r"([^:;]+):([^;]+)", node.get("style", ""))})
        # Transform belongs only to this element, not inherited CSS.
        mat = matrix @ transform_matrix(node.get("transform"))
        scale = math.sqrt(abs(np.linalg.det(mat[:2, :2])))
        if tag in ("svg", "g"):
            child_shapes = shapes
            if tag == "g" and node.get("data-edit-name"):
                group = shapes.add_group_shape()
                title = node.find(f"{{{SVG_NS}}}title")
                label = node.get("data-edit-name")
                description = title.text if title is not None else "Editable diagram group"
                name_shape(group, f"{context} · {label}", description)
                child_shapes = group.shapes
            for child in node:
                self._walk(child, child_shapes, css, mat, defs, context)
            return
        if tag == "use":
            href = node.get(XLINK) or node.get("href")
            target = defs[href[1:]]
            local = mat @ transform_matrix(f"translate({node.get('x', 0)} {node.get('y', 0)})")
            self._walk(target, shapes, css, local, defs, context)
            return
        style = {
            "fill": css.get("fill", "black"),
            "stroke": css.get("stroke", "none"),
            "width": float(css.get("stroke-width", "1").removesuffix("px")) * scale,
            "opacity": float(css.get("opacity", 1)),
            "fill_opacity": float(css.get("fill-opacity", 1)),
            "stroke_opacity": float(css.get("stroke-opacity", 1)),
            "dash": css.get("stroke-dasharray"),
            "cap": css.get("stroke-linecap", "round"),
            "arrow": css.get("marker-end", "none") != "none",
        }
        if style["dash"] and style["dash"] != "none":
            style["dash"] = " ".join(str(float(n) * scale) for n in re.findall(r"[\d.]+", style["dash"]))
        name = f"{context} · {node.get('id') or tag}"
        if tag == "path":
            path_shape(shapes, node.get("d"), mat, name, **style)
        elif tag in ("circle", "ellipse"):
            cx, cy = float(node.get("cx", 0)), float(node.get("cy", 0))
            rx = float(node.get("r") or node.get("rx"))
            ry = float(node.get("r") or node.get("ry"))
            x0, y0 = point(mat, (cx - rx, cy - ry))
            x1, y1 = point(mat, (cx + rx, cy + ry))
            ellipse(shapes, min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0), name=name, **style)
        elif tag == "rect":
            x, y = float(node.get("x", 0)), float(node.get("y", 0))
            rw, rh = float(node.get("width")), float(node.get("height"))
            a, b = point(mat, (x, y)), point(mat, (x + rw, y + rh))
            gradient = style["fill"].startswith("url(")
            if gradient:
                gradient_id = style["fill"][5:-1]
                style["fill"] = "none"
            shape = rect(shapes, a[0], a[1], b[0] - a[0], b[1] - a[1],
                         radius=float(node.get("rx", 0)) * scale, name=name, **style)
            if gradient:
                self._gradient(shape, defs[gradient_id])
        elif tag == "text":
            text = "".join(node.itertext())
            x, y = point(mat, (float(node.get("x", 0)), float(node.get("y", 0))))
            fs = css.get("font-size")
            if fs is None:
                match = re.search(r"([\d.]+)px", css.get("font", ""))
                fs = match[1] if match else "12"
            fs = float(str(fs).replace("px", "")) * scale
            width = max(fs * .7 * len(text), fs * 2)
            align = {"start": "left", "middle": "center", "end": "right"}.get(css.get("text-anchor", "start"), "left")
            left = x - (width / 2 if align == "center" else width if align == "right" else 0)
            textbox(shapes, text, left, y - fs * 1.02, width, fs * 1.22, size=fs,
                    fill=css.get("fill", "black"),
                    bold=css.get("font-weight", "400") in ("bold", "550", "570", "600", "650", "700"),
                    align=align, name=f"{context} · {text}")
        elif tag in ("polygon", "polyline"):
            values = [float(v) for v in re.findall(r"[-\d.]+", node.get("points", ""))]
            pts = list(zip(values[::2], values[1::2]))
            commands = [("moveTo", (pts[0],))] + [("lineTo", (p,)) for p in pts[1:]]
            if tag == "polygon":
                commands.append(("closePath", ()))
            freeform(shapes, commands, mat, name, **style)
        elif tag == "line":
            d = f"M{node.get('x1', 0)} {node.get('y1', 0)}L{node.get('x2', 0)} {node.get('y2', 0)}"
            path_shape(shapes, d, mat, name, **style)
        else:
            self.unsupported.append({"tag": tag, "context": context})
            raise ValueError(f"Unsupported SVG element {tag} in {context}")

    @staticmethod
    def _gradient(shape, gradient):
        sppr = shape._element.spPr
        for node in list(sppr):
            if etree.QName(node).localname in ("noFill", "solidFill", "gradFill"):
                sppr.remove(node)
        fill = OxmlElement("a:gradFill")
        fill.set("rotWithShape", "1")
        stops = OxmlElement("a:gsLst")
        for stop in gradient:
            if etree.QName(stop).localname != "stop":
                continue
            value = stop.get("offset", "0")
            pos = float(value.rstrip("%")) / (100 if value.endswith("%") else 1)
            s = OxmlElement("a:gs")
            s.set("pos", str(round(pos * 100000)))
            c = OxmlElement("a:srgbClr")
            c.set("val", color(stop.get("stop-color"))[0])
            s.append(c)
            stops.append(s)
        fill.append(stops)
        linear = OxmlElement("a:lin")
        linear.set("ang", "0")
        linear.set("scaled", "1")
        fill.append(linear)
        sppr.insert(2, fill)
