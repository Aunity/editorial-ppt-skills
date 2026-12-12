"""Stage an explicit file allowlist; keep the previous managed preview as a backup."""
import argparse
import hashlib
import json
import shutil
import tempfile
import uuid
from pathlib import Path


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--include", nargs="+", required=True, help="Relative files or glob patterns")
    args = ap.parse_args()
    root, output = args.root.resolve(), args.output.absolute()
    if not root.is_dir() or output.is_symlink() or output.resolve() == root:
        ap.error("Use a real source directory and a distinct non-symlink output directory.")
    marker = "preview-manifest.json"
    if output.exists():
        try:
            owned = json.loads((output / marker).read_text()).get("format") == "slide-preview-files/v1"
        except (OSError, ValueError):
            owned = False
        if not owned:
            ap.error("Existing output is not managed by this script; choose a new output directory.")
    files = {}
    for pattern in args.include:
        if Path(pattern).is_absolute() or ".." in Path(pattern).parts:
            ap.error("Include patterns must be relative paths within --root.")
        matches = sorted(root.glob(pattern))
        if not matches:
            ap.error("No matches: " + pattern)
        for p in matches:
            if p.is_dir() and not p.is_symlink():
                continue
            rel = p.relative_to(root)
            if any(x.startswith(".") for x in rel.parts) or rel.name == marker:
                ap.error("Hidden files and reserved manifest names are not publishable.")
            if p.is_symlink() or any(q.is_symlink() for q in p.parents if q != root) or not p.is_file():
                ap.error("Only regular files without symlink traversal can be staged: " + str(rel))
            if not p.resolve().is_relative_to(root) or p.resolve().is_relative_to(output.resolve()):
                ap.error("Input escapes the source or includes the output: " + str(rel))
            files[str(rel)] = p
    if not files:
        ap.error("The allowlist selected no files.")
    output.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".preview-stage-", dir=output.parent))
    backup = None
    try:
        records = []
        for rel, src in files.items():
            dst = stage / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            records.append({"path": rel, "sha256": hashlib.sha256(dst.read_bytes()).hexdigest()})
        (stage / marker).write_text(json.dumps({"format": "slide-preview-files/v1", "files": records}, indent=2) + "\n")
        if output.exists():
            backup = output.with_name(output.name + ".previous-" + uuid.uuid4().hex[:8])
            output.rename(backup)
        try:
            stage.rename(output)
        except Exception:
            if backup and not output.exists():
                backup.rename(output)
            raise
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    print(json.dumps({"output": str(output), "files": len(files), "backup": str(backup) if backup else None}))


if __name__ == "__main__":
    main()
