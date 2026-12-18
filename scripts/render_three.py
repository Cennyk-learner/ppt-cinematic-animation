"""Render a trusted Three.js scene module to PNG frames and a PowerPoint GIF.

The module exports create(THREE, width, height, local), returning {scene, camera, update}.
update(t) sets the absolute pose for t in [0,1] (looping shots exclude 1).
Run from a project containing node_modules/three or supply --three-dir.
"""

import argparse
import base64
import hashlib
import io
import json
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

from pack_scene_frames import pack


ORIGIN = "https://scene.invalid/"
HTML = """<!doctype html><meta charset="utf-8">
<script type="importmap">{"imports":{"three":"./three.module.js"}}</script>
<link rel="icon" href="data:,">"""
INIT = """async ([width, height, local]) => {
    const THREE = await import('three');
    const {create} = await import('./scene.js');
    const renderer = new THREE.WebGLRenderer({
        alpha: true, antialias: true, preserveDrawingBuffer: true
    });
    renderer.setSize(width, height);
    const {scene, camera, update} = await create(THREE, width, height, local);
    window.frame = async t => {
        await update(t);
        renderer.render(scene, camera);
        if (renderer.getContext().isContextLost()) throw Error('WebGL context lost');
        return renderer.domElement.toDataURL('image/png').split(',')[1];
    };
    return THREE.REVISION;
}"""


def render(args, folder):
    # Serve only the requested module and the two local Three.js modules.
    files = {"scene.js": args.scene}
    for name in ("three.module.js", "three.core.js"):
        files[name] = args.three_dir / "build" / name
    for path in files.values():
        if not path.is_file():
            raise FileNotFoundError(path)

    def serve(route):
        url = route.request.url
        if url == ORIGIN:
            route.fulfill(body=HTML, content_type="text/html")
        elif url.startswith(ORIGIN) and url[len(ORIGIN):] in files:
            route.fulfill(path=files[url[len(ORIGIN):]], content_type="text/javascript")
        else:
            route.abort()

    size = args.width, args.height
    plate = None
    if args.backplate:
        with Image.open(args.backplate) as image:
            if image.size != size or image.convert("RGBA").getchannel("A").getextrema()[0] < 255:
                raise ValueError("Use an opaque backplate cropped to the exact render size")
            plate = image.convert("RGBA")

    frames = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chromium", args=["--enable-gpu"])
        page = browser.new_page(service_workers="block")
        page.route("**/*", serve)
        page.goto(ORIGIN)
        revision = page.evaluate(INIT, [*size, plate is not None])
        for i in range(args.frames):
            t = i / (args.frames if args.loop else args.frames - 1)
            png = base64.b64decode(page.evaluate("t => window.frame(t)", t))
            with Image.open(io.BytesIO(png)) as image:
                image = image.convert("RGBA")
                if plate is not None:
                    if image.getchannel("A").getextrema()[0] == 255:
                        raise ValueError("For --backplate, leave scene.background null")
                    image = Image.alpha_composite(plate, image)
                if image.getchannel("A").getextrema()[0] < 255:
                    raise ValueError("Set scene.background or pass a matching --backplate")
                path = folder / f"frame_{i:04d}.png"
                image.convert("RGB").save(path)
                frames.append(path)
        browser.close()
    return frames, revision


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("scene", type=Path, help="Single ES module authored for this scene")
    cli.add_argument("output", type=Path, help="New directory for frames and motion.gif")
    cli.add_argument("--three-dir", type=Path, default=Path("node_modules/three"))
    cli.add_argument("--width", type=int, default=960)
    cli.add_argument("--height", type=int, default=540)
    cli.add_argument("--fps", type=float, default=20)
    cli.add_argument("--frames", type=int, default=80)
    cli.add_argument("--loop", action="store_true")
    cli.add_argument("--backplate", type=Path, help="Exact background crop for a local effect")
    args = cli.parse_args()
    if min(args.width, args.height) < 1 or args.frames < 2 or not 1 <= args.fps <= 50:
        cli.error("Use positive dimensions, at least 2 frames and 1–50 fps")
    if args.output.exists():
        cli.error("Choose a new directory to preserve earlier shots")
    folder = args.output / "frames"
    folder.mkdir(parents=True)
    frames, revision = render(args, folder)
    gif = args.output / "motion.gif"
    pack(frames, gif, args.fps, args.loop)
    with Image.open(gif) as image:
        if image.n_frames < 2:
            raise ValueError("The rendered GIF is static. Check the camera and update(t)")
    record = dict(three_revision=revision, frames=len(frames), fps=args.fps, loop=args.loop,
                  source_sha256=hashlib.sha256(args.scene.read_bytes()).hexdigest(),
                  gif_sha256=hashlib.sha256(gif.read_bytes()).hexdigest())
    (args.output / "render.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    print(f"Three r{revision} · {len(frames)} frames · {gif}")


if __name__ == "__main__":
    main()
