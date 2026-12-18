"""Check motion actually referenced by slides in presentation order.

Full mode checks the technical minimum. Screen direction, legibility, meaningful
3D and visual quality still need source inspection and a real playback review.
"""

import argparse
import hashlib
import io
import posixpath
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from PIL import Image

R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def parts(archive, owner):
    folder, filename = posixpath.split(owner)
    rels = posixpath.join(folder, "_rels", filename + ".rels")
    if rels not in archive.namelist():
        return {}
    return {
        rel.get("Id"): posixpath.normpath(posixpath.join(folder, rel.get("Target"))).lstrip("/")
        for rel in ET.fromstring(archive.read(rels)) if rel.get("TargetMode") != "External"
    }


def read_slides(deck):
    with ZipFile(deck) as archive:
        main = "ppt/presentation.xml"
        presentation = ET.fromstring(archive.read(main))
        slides = parts(archive, main)
        cache = {}
        for item in presentation.findall("./{*}sldIdLst/{*}sldId"):
            name = slides[item.get(R + "id")]
            slide = ET.fromstring(archive.read(name))
            rels = parts(archive, name)
            gifs = {}
            for pic in slide.findall(".//{*}pic"):
                props = pic.find("./{*}nvPicPr/{*}cNvPr")
                if props is not None and props.get("hidden") in ("1", "true"):
                    continue
                for blip in pic.findall("./{*}blipFill/{*}blip"):
                    path = rels.get(blip.get(R + "embed"), "")
                    if not path.lower().endswith(".gif"):
                        continue
                    if path not in cache:
                        data = archive.read(path)
                        with Image.open(io.BytesIO(data)) as image:
                            loops = image.info.get("loop")
                            mode = "once" if loops is None else "loop" if loops == 0 else "repeat"
                            cache[path] = (hashlib.sha256(data).hexdigest(), mode, image.n_frames)
                    digest, mode, count = cache[path]
                    if count > 1:
                        gifs[digest] = mode
            effects = slide.findall(".//{*}timing//{*}cTn[@presetClass]")
            move = any(slide.find(".//{*}timing//{*}" + t) is not None
                       for t in ("animMotion", "animScale", "animRot"))
            transitions = {child.tag.split("}")[-1]
                           for tr in slide.findall(".//{*}transition") for child in tr
                           if not child.tag.endswith("}extLst")}
            yield dict(gifs=gifs, native=len(effects), move=move, transitions=transitions,
                       hidden=slide.get("show") in ("0", "false"))


def audit(rows, three, scope=None, no_transitions=False, report_only=False):
    errors = []
    visible = {n for n, row in enumerate(rows, 1) if not row["hidden"]}
    targets = visible if scope is None else set(scope)
    if not targets or not targets <= visible:
        return ["Check slide numbers. Select at least one visible slide in presentation order."]
    selected = {n: rows[n - 1] for n in sorted(targets)}
    modes = set()
    matched = set()
    for n, row in selected.items():
        gifs = row["gifs"]
        modes.update(gifs.values())
        matches = three.keys() & gifs.keys()
        matched.update(matches)
        overlay = ", ".join(three[x] for x in sorted(matches))
        print(f"{n:3d}  native={row['native']:3d}  transform={int(row['move'])}  "
              f"GIF={','.join(gifs.values()) or '-'}  3D file={overlay or '-'}  "
              f"transition={','.join(sorted(row['transitions'])) or '-'}")
        if no_transitions and row["transitions"]:
            errors.append(f"Slide {n} contains a prohibited transition")
        if not report_only and not (gifs or row["move"] or "morph" in row["transitions"]):
            errors.append(f"Slide {n} lacks a moving picture, transform or Morph. Check subject motion.")
    for key in three.keys() - matched:
        errors.append(f"Rendered GIF not embedded as animation in scope: {three[key]}")
    if report_only:
        return errors
    if not matched:
        errors.append("Missing a matching Three.js render. Supply its actual GIF with --three.")
    for mode in ("once", "loop"):
        if mode not in modes:
            errors.append(f"Missing GIF playback type: {mode}")
    if not any(row["native"] for row in selected.values()):
        errors.append("Missing native animation timeline")
    if not any(row["move"] for row in selected.values()):
        errors.append("Missing native motion path, scale or rotation")
    if sum(bool(row["gifs"]) for row in selected.values()) * 2 < len(selected):
        errors.append("Most selected slides lack rendered animation. Rework the main sequences.")
    if not no_transitions and scope is None and len(selected) > 1:
        if not any("morph" in selected[n]["transitions"] for n in sorted(selected)[1:]):
            errors.append("Missing Morph between slides. Use --no-transitions when prohibited.")
    return errors


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("deck", type=Path)
    cli.add_argument("--three", type=Path, nargs="+", default=[],
                     help="Original GIFs from the Three.js render, matched by SHA-256")
    cli.add_argument("--slides", help="Only for local work, e.g. 3,6. Preserve slide boundaries.")
    cli.add_argument("--no-transitions", action="store_true", help="Reject slide transitions")
    cli.add_argument("--report-only", action="store_true",
                     help="Inventory for explicit exceptions. Still enforce supplied files and bans.")
    args = cli.parse_args()
    try:
        scope = [int(x) for x in args.slides.split(",")] if args.slides else None
    except ValueError:
        cli.error("--slides expects comma-separated slide numbers")
    three = {hashlib.sha256(p.read_bytes()).hexdigest(): p.name for p in args.three}
    errors = audit(list(read_slides(args.deck)), three, scope, args.no_transitions, args.report_only)
    if errors:
        cli.exit(1, "\n".join(errors) + "\n")
    status = "Inventory only" if args.report_only else "Structural checks passed"
    print(status + ". Verify scene sources, composition and motion in Slide Show.")


if __name__ == "__main__":
    main()
