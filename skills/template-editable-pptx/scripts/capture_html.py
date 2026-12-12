"""Capture visible fixed-canvas slides with Playwright; assets must be local files."""
import argparse
import json
import os
import posixpath
from pathlib import Path
from urllib.parse import unquote, urlsplit


def local_asset(url, base_url, prefix, root):
    u, b = urlsplit(url), urlsplit(base_url)
    if u.scheme == "file":
        candidate = Path(unquote(u.path)).resolve()
    elif u.scheme in ("http", "https") and (u.scheme, u.netloc) == (b.scheme, b.netloc):
        prefix = prefix or posixpath.dirname(b.path) + "/"
        if not prefix.endswith("/"):
            prefix += "/"
        decoded = unquote(u.path)
        if not decoded.startswith(prefix):
            raise ValueError("Image URL is outside --asset-url-prefix: " + decoded)
        candidate = (root / decoded[len(prefix):]).resolve()
    else:
        raise ValueError("Localize external/data/blob images before capture.")
    if not candidate.is_relative_to(root) or not candidate.is_file():
        raise ValueError("Image must resolve to a regular file beneath --asset-root.")
    return str(candidate.relative_to(root))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--url", action="append", required=True, help="Repeat for separately navigated pages")
    ap.add_argument("--selector", default=".slide")
    ap.add_argument("--exclude")
    ap.add_argument("--asset-root", type=Path, required=True)
    ap.add_argument("--asset-url-prefix")
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--screenshots", type=Path)
    ap.add_argument("--viewport", default="1600x900")
    ap.add_argument("--browser-executable", type=Path)
    args = ap.parse_args()
    from playwright.sync_api import sync_playwright
    root = args.asset_root.resolve()
    width, height = map(int, args.viewport.lower().split("x"))
    source = Path(__file__).with_name("capture_dom.js").read_text()
    slides = []
    with sync_playwright() as p:
        kwargs = {"headless": True}
        if args.browser_executable:
            kwargs["executable_path"] = str(args.browser_executable)
        browser = p.chromium.launch(**kwargs)
        try:
            page = browser.new_page(viewport={"width": width, "height": height})
            for url in args.url:
                page.goto(url, wait_until="networkidle")
                page.evaluate("async()=>{await document.fonts.ready;await Promise.all([...document.images].map(i=>i.decode()));await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));}")
                rows = page.evaluate(source, {"selector": args.selector, "exclude": args.exclude})
                for row in rows:
                    for item in row["items"]:
                        if item["type"] == "image":
                            item["src"] = local_asset(item["src"], url, args.asset_url_prefix, root)
                    if args.screenshots:
                        args.screenshots.mkdir(parents=True, exist_ok=True)
                        page.locator(args.selector).nth(row["source_index"]).screenshot(path=str(args.screenshots / f"slide-{len(slides)+1}.png"))
                    slides.append(row)
        finally:
            browser.close()
    if len({json.dumps(s["canvas"], sort_keys=True) for s in slides}) != 1:
        ap.error("All slides must share a canvas size.")
    # Keep the body face editable in one place. Only distinct faces need overrides.
    font = slides[0].get("font") or "Arial"
    for slide in slides:
        slide.pop("font", None)
        for item in slide["items"]:
            if item.get("font") in (None, font):
                item.pop("font", None)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    scene = {"format": "editable-deck-scene/v1", "canvas": slides[0]["canvas"],
             "asset_root": os.path.relpath(root, args.output.resolve().parent), "font": font, "slides": slides}
    args.output.write_text(json.dumps(scene, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"slides": len(slides), "warnings": sum(len(s["warnings"]) for s in slides), "output": str(args.output)}))


if __name__ == "__main__":
    main()
