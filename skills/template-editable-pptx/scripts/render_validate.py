"""Render a PPTX locally and verify text, geometry IDs and edit/save/reopen."""
import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

import fitz
from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE_TYPE

from build_pptx import asset_path, flatten


def normalize(text):
    return re.sub(r"\s+"," ",text).strip()


def expected_text(items,root):
    result=[]
    for item in items:
        if item["type"]=="text":
            result.append(item["text"])
        elif item["type"]=="group":
            result.extend(expected_text(item["items"],root))
        elif item["type"]=="svg" or (item["type"]=="image" and Path(item["src"]).suffix.lower()==".svg"):
            doc=etree.fromstring(item["svg"].encode()) if item["type"]=="svg" else etree.parse(str(asset_path(root,item["src"]))).getroot()
            result.extend("".join(e.itertext()) for e in doc.iter() if isinstance(e.tag,str) and etree.QName(e).localname=="text")
    return [normalize(t) for t in result if t.strip()]


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("pptx",type=Path)
    ap.add_argument("--scene",type=Path,required=True)
    ap.add_argument("--output-dir",type=Path,required=True)
    ap.add_argument("--renderer",default="libreoffice")
    ap.add_argument("--timeout",type=int,default=180)
    a=ap.parse_args()
    out=a.output_dir.resolve();out.mkdir(parents=True,exist_ok=True)
    checks=[]
    def check(name,ok,details=None): checks.append({"name":name,"pass":bool(ok),"details":details})
    artifact_hash=hashlib.sha256(a.pptx.read_bytes()).hexdigest()
    scene=json.loads(a.scene.read_text());root=(a.scene.resolve().parent/scene.get("asset_root",".")).resolve()
    prs=Presentation(a.pptx)
    check("Page count",len(prs.slides)==len(scene["slides"]))
    expected=[expected_text(s["items"],root) for s in scene["slides"]]
    for i,slide in enumerate(prs.slides):
        text=[normalize(s.text) for s in flatten(slide.shapes) if s.has_text_frame and s.text.strip()]
        missing=[t for t in expected[i] if t not in text]
        check(f"Slide {i+1} source text remains native",not missing,missing)
    all_shapes=[s for sl in prs.slides for s in flatten(sl.shapes)]
    target=next((s for s in all_shapes if s.has_text_frame and s.text.strip()),None)
    if target:
        target.text_frame.paragraphs[0].runs[0].text="EDITABILITY_CHECK"
        shape=next((s for s in all_shapes if s.shape_type==MSO_SHAPE_TYPE.AUTO_SHAPE and not s.text.strip()),None)
        if shape:
            shape.fill.solid();shape.fill.fore_color.rgb=RGBColor(19,43,67)
        mem=io.BytesIO();prs.save(mem);mem.seek(0)
        reopened=Presentation(mem)
        edited=[s for sl in reopened.slides for s in flatten(sl.shapes)]
        check("Text edit/save/reopen",any(s.has_text_frame and "EDITABILITY_CHECK" in s.text for s in edited))
        if shape:
            check("Native geometry edit/save/reopen",any(s.name==shape.name and s.shape_type==MSO_SHAPE_TYPE.AUTO_SHAPE
                  and str(s.fill.fore_color.rgb)=="132B43" for s in edited if s.name==shape.name))
    else:
        check("Editable text exists",not any(expected))
    check("Smoke edit leaves original intact",hashlib.sha256(a.pptx.read_bytes()).hexdigest()==artifact_hash)
    issues=[];external=[]
    a_ns="{http://schemas.openxmlformats.org/drawingml/2006/main}"
    p_ns="{http://schemas.openxmlformats.org/presentationml/2006/main}"
    order={t:i for i,t in enumerate(["noFill","solidFill","gradFill","pattFill","prstDash","custDash","round","bevel","miter","headEnd","tailEnd","extLst"])}
    with zipfile.ZipFile(a.pptx) as z:
        check("ZIP integrity",z.testzip() is None)
        for name in z.namelist():
            if name.endswith((".xml",".rels")):
                doc=etree.fromstring(z.read(name))
                if re.fullmatch(r"ppt/slides/slide\d+\.xml",name):
                    ids=[e.get("id") for e in doc.iter(p_ns+"cNvPr")]
                    if len(ids)!=len(set(ids)):issues.append(name+": duplicate ids")
                    for line in doc.iter(a_ns+"ln"):
                        seq=[order[etree.QName(e).localname] for e in line]
                        if seq!=sorted(seq):issues.append(name+": line property order")
                if name.endswith(".rels"):
                    external.extend(e.get("Target") for e in doc if e.get("TargetMode")=="External")
    check("Unique shape IDs and DrawingML line order",not issues,issues)
    renderer=shutil.which(a.renderer)
    if not renderer: raise RuntimeError("Renderer unavailable; install in an approved environment or use a supported office renderer.")
    version=subprocess.run([renderer,"--version"],capture_output=True,text=True,timeout=20).stdout.strip()
    with tempfile.TemporaryDirectory(prefix="slide-render-") as temp:
        profile=Path(temp)/"profile"
        fresh=Path(temp)/"rendered"
        fresh.mkdir()
        env=dict(os.environ,SAL_USE_VCLPLUGIN="svp",DCONF_PROFILE="/dev/null",
                 XDG_CACHE_HOME=str(Path(temp)/"cache"),XDG_CONFIG_HOME=str(Path(temp)/"config"))
        cmd=[renderer,"-env:UserInstallation="+profile.as_uri(),"--headless","--convert-to","pdf","--outdir",str(fresh),str(a.pptx.resolve())]
        run=subprocess.run(cmd,capture_output=True,text=True,env=env,timeout=a.timeout)
        pdf_path=out/(a.pptx.stem+".pdf")
        generated=fresh/pdf_path.name
        (out/"renderer.log").write_text(run.stdout+"\n"+run.stderr)
        if run.returncode or not generated.is_file():
            raise RuntimeError("Office rendering failed; inspect renderer.log.")
        shutil.copy2(generated,pdf_path)
    pdf=fitz.open(pdf_path)
    check("Rendered page count",len(pdf)==len(scene["slides"]))
    clipped=[]
    for i,page in enumerate(pdf):
        check(f"Slide {i+1} aspect ratio",abs(page.rect.width/page.rect.height-scene["canvas"]["width"]/scene["canvas"]["height"])<.001)
        text=normalize(page.get_text())
        missing=[s for s in expected[i] if s not in text]
        check(f"Slide {i+1} text present in rendered PDF",not missing,missing)
        for word in page.get_text("words"):
            if word[0]<-.2 or word[1]<-.2 or word[2]>page.rect.width+.2 or word[3]>page.rect.height+.2:
                clipped.append([i+1,word[4]])
        scale=1600/page.rect.width
        page.get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False).save(out/f"slide-{i+1}.png")
    check("Rendered text within page boundaries",not clipped,clipped)
    result={"artifact_sha256":artifact_hash,"renderer":version,"checks":checks,"passed":all(c["pass"] for c in checks),
            "external_relationships":external,"visual_review":"pending: inspect every generated PNG",
            "limitations":["Office rendering is not a scientific/content review.","Desktop PowerPoint compatibility is not implied."]}
    (out/"validation.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps({"passed":result["passed"],"checks":len(checks),"failures":[c for c in checks if not c["pass"]]},ensure_ascii=False))
    if not result["passed"]: raise SystemExit(1)


if __name__=="__main__":
    main()
