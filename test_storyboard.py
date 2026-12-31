import unittest
from unittest.mock import patch
from pathlib import Path
import storyboard as s


class LayoutTests(unittest.TestCase):
    def setUp(self):
        self.frame = ["one.jpg", None, 1, "0–2", "Коротко"]

    def layout(self, frames, **options):
        return s.plan({"title": "Проверка", "frames": frames, "out": "sheet.jpg"}, **options)

    def test_long_word_within_column_without_loss(self):
        self.frame[4] = "Д" * 120
        page = self.layout([self.frame])
        self.assertEqual("".join(t for x,y,t,f in page.lines if t.startswith("Д")), "Д"*120)
        for x,y,t,f in page.lines:
            l,top,r,b = f.getbbox(t)
            self.assertGreaterEqual(x+l, 0)
            self.assertLessEqual(x+r, 436)
            self.assertLessEqual(y+b, page.height)

    def test_long_caption_pushes_next_row_down(self):
        frames = [self.frame] * 5
        short = self.layout(frames)
        frames[2] = self.frame[:4] + ["Пример строки. " * 45]
        tall = self.layout(frames)
        edge = tall.tiles[-1][1]
        self.assertGreater(edge, short.tiles[-1][1])
        for x,y,t,f in tall.lines:
            if x > 440:
                self.assertLess(y+f.getbbox(t)[3], edge)

    def test_explicit_newline(self):
        self.frame[4] = "Слева\nСправа"
        self.assertEqual([t for x,y,t,f in self.layout([self.frame]).lines][-2:], ["Слева","Справа"])

    def test_invalid_crop(self):
        for crop in ([0,0,2,1],[0,1,1,0],[0,0,0,1],["x",0,1,1]):
            self.frame[1] = crop
            with self.assertRaises(ValueError):
                self.layout([self.frame])

    def test_empty(self):
        with self.assertRaises(ValueError):
            self.layout([])

    def test_font_fallback(self):
        font = s.font_for(19)
        with patch.object(s, "FONTS", ["absent-987.ttf", font.path]):
            self.assertGreater(s.font_for(19).getlength("Я"), 0)

    def test_bad_explicit_font(self):
        with self.assertRaises(ValueError):
            self.layout([self.frame], font="absent-987.ttf")

    def test_relative_input(self):
        self.assertEqual(self.layout([self.frame], base=Path("demo")).tiles[0][2], Path("demo/one.jpg"))

    def test_dry_run_never_opens_images(self):
        with patch.object(s.Image,"new",side_effect=AssertionError), patch.object(s.Image,"open",side_effect=AssertionError):
            s.main([str(Path(__file__).with_name("Пример.json")), "--check"])

    def test_crop_pixels(self):
        self.assertEqual(s.box((800,600), [0.25,0,0.75,1]), (200,0,600,600))
        with self.assertRaises(ValueError):
            s.box((10,10), [0,0,0.001,1])

    def test_existing_file_protected(self):
        with patch.object(s.Image, "new", side_effect=AssertionError):
            with self.assertRaises(FileExistsError):
                s.export(self.layout([self.frame]), Path(__file__))

    def test_export_geometry_without_pixels(self):
        from unittest.mock import MagicMock
        source = MagicMock(size=(800,600))
        self.frame[1] = [0.25,0,0.75,1]
        out = MagicMock()
        out.exists.return_value = False
        with (patch.object(s.Image, "new") as canvas,
              patch.object(s.Image, "open"),
              patch.object(s.ImageOps, "exif_transpose") as orient,
              patch.object(s.ImageOps, "fit") as fit,
              patch.object(s.ImageDraw, "Draw")):
            orient.return_value.convert.return_value = source
            s.export(self.layout([self.frame]), out)
            source.crop.assert_called_once_with((200,0,600,600))
            self.assertEqual(fit.call_args.args[1], (420,746))
            sheet = canvas.return_value.__enter__.return_value
            self.assertEqual(sheet.save.call_args.kwargs["format"], "JPEG")
            out.open.assert_called_once_with("xb")
