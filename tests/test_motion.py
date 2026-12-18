"""Test the deck checks on in-memory presentation parts. No Office installation required."""

import hashlib
import io
import unittest
from contextlib import redirect_stdout
from zipfile import ZipFile

from PIL import Image
from scripts.audit_motion import R, audit, read_slides


def picture(loop=False, static=False):
    out = io.BytesIO()
    first = Image.new("RGB", (4, 4), "navy")
    frames = [] if static else [Image.new("RGB", (4, 4), "gold")]
    first.save(out, format="GIF", save_all=True, append_images=frames, duration=50,
               **({"loop": 0} if loop else {}))
    return out.getvalue()


SHOT = picture()
RENDERS = {hashlib.sha256(SHOT).hexdigest(): "shot.gif"}


def deck():
    file = io.BytesIO()
    with ZipFile(file, "w") as z:
        # The slide order intentionally differs from the file numbering.
        z.writestr("ppt/presentation.xml", f'<root xmlns:r="{R[1:-1]}"><sldIdLst>'
                   '<sldId r:id="a"/><sldId r:id="b"/><sldId r:id="c"/></sldIdLst></root>')
        z.writestr("ppt/_rels/presentation.xml.rels", '<Relationships>'
                   '<Relationship Id="a" Target="slides/slide2.xml"/>'
                   '<Relationship Id="b" Target="slides/slide1.xml"/>'
                   '<Relationship Id="c" Target="slides/slide3.xml"/></Relationships>')
        z.writestr("ppt/media/shot.gif", SHOT)
        z.writestr("ppt/media/loop.gif", picture(loop=True))
        z.writestr("ppt/media/still.gif", picture(static=True))
        for i, name in enumerate(("loop", "shot", "still"), 1):
            z.writestr(f"ppt/slides/_rels/slide{i}.xml.rels", '<Relationships>'
                       f'<Relationship Id="used" Target="../media/{name}.gif"/>'
                       '<Relationship Id="unused" Target="../media/shot.gif"/></Relationships>')
            transition = "<transition><morph/></transition>" if i == 1 else ""
            visible = int(i != 3)
            z.writestr(f"ppt/slides/slide{i}.xml", f'<sld xmlns:r="{R[1:-1]}" show="{visible}">'
                       '<pic><blipFill><blip r:embed="used"/></blipFill></pic>'
                       '<timing><cTn presetClass="path"><animMotion/></cTn></timing>'
                       f'{transition}</sld>')
    return list(read_slides(file))


class MotionChecks(unittest.TestCase):
    def check(self, rows, renders=RENDERS, **kwargs):
        with redirect_stdout(io.StringIO()):
            return audit(rows, renders, **kwargs)

    def test_visible_order_and_embedded_only(self):
        rows = deck()
        self.assertEqual(list(rows[0]["gifs"].values()), ["once"])
        self.assertEqual(list(rows[1]["gifs"].values()), ["loop"])
        self.assertFalse(rows[2]["gifs"])
        self.assertFalse(self.check(rows))
        self.assertTrue(self.check(rows, scope=[3]))

    def test_missing_or_unmatched_render(self):
        rows = deck()
        self.assertTrue(self.check(rows, {}))
        self.assertTrue(self.check(rows, {"other": "missing.gif"}))
        rows[0]["gifs"] = {}
        self.assertTrue(self.check(rows))

    def test_morph_and_banned_transitions(self):
        rows = deck()
        self.assertTrue(self.check(rows, no_transitions=True))
        self.assertTrue(self.check(rows, no_transitions=True, report_only=True))
        rows[1]["transitions"] = set()
        self.assertTrue(self.check(rows))
        self.assertFalse(self.check(rows, no_transitions=True))

    def test_local_scope_and_restrained_inventory(self):
        rows = deck()
        rows[0]["gifs"].update(rows[1]["gifs"])
        self.assertFalse(self.check(rows, scope=[1], no_transitions=True))
        self.assertTrue(self.check(rows, scope=[2]))
        self.assertFalse(self.check(rows, {}, scope=[2], report_only=True))

    def test_native_volume_does_not_replace_subject_motion(self):
        rows = deck()
        row = dict(native=200, move=True, transitions=set(), gifs={}, hidden=False)
        self.assertTrue(self.check(rows + [row] * 9))
        self.assertTrue(self.check(rows + [dict(row, move=False)]))


if __name__ == "__main__":
    unittest.main()
