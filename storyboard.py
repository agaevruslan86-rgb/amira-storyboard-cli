"""Local storyboard layout and optional JPEG export."""
import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

FONTS = ("Arial Unicode.ttf", "Arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf",
         "/System/Library/Fonts/Supplemental/Arial.ttf", "C:/Windows/Fonts/arial.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
PAD, WIDTH, HEIGHT = 16, 420, 746


def font_for(size, font=None):
    for name in ([font] if font else FONTS):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    raise ValueError("Не найден шрифт. Укажите файл с кириллицей через --font.")


def wrap(text, face, width):
    def fits(value):
        left, _, right, _ = face.getbbox(value)
        return right - left <= width

    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split():
            candidate = (line + " " + word).strip()
            if fits(candidate):
                line = candidate
                continue
            if line:
                yield line
            line = ""
            for char in word:
                if not fits(line + char):
                    if not line:
                        raise ValueError("Символ шире колонки.")
                    yield line
                    line = ""
                line += char
        yield line


@dataclass
class Page:
    width: int
    height: int = 0
    tiles: list = field(default_factory=list)
    lines: list = field(default_factory=list)

    def label(self, x, y, text, face, width):
        for line in wrap(text, face, width):
            left, top, _, bottom = face.getbbox(line)
            self.lines.append((x-left, y-top, line, face))
            y += max(face.size, bottom-top) + 6
        return y


def validate_crop(crop):
    if crop is None:
        return
    if not isinstance(crop, list) or len(crop) != 4 or not all(
            type(v) in (int, float) and 0 <= v <= 1 for v in crop):
        raise ValueError("Обрезка требует четыре числа от 0 до 1.")
    if crop[0] >= crop[2] or crop[1] >= crop[3]:
        raise ValueError("Пустая область обрезки.")


def box(size, crop):
    validate_crop(crop)
    if crop is None:
        return (0, 0, *size)
    coords = tuple(round(v*n) for v,n in zip(crop, size*2))
    if coords[0] >= coords[2] or coords[1] >= coords[3]:
        raise ValueError("Пустая область обрезки.")
    return coords


def plan(spec, base=Path("."), font=None):
    if not isinstance(spec, dict) or not isinstance(spec.get("title"), str):
        raise ValueError("Укажите заголовок title.")
    frames = spec.get("frames")
    if not isinstance(frames, list) or not frames:
        raise ValueError("Список frames пуст или отсутствует.")
    cols = min(4, len(frames))
    page = Page(PAD + cols*(WIDTH+PAD))
    title, number, body = [font_for(n, font) for n in (34,22,19)]
    y = page.label(PAD, PAD, spec["title"], title, page.width-2*PAD) + PAD
    for start in range(0, len(frames), cols):
        end = y
        for col, frame in enumerate(frames[start:start+cols]):
            if not isinstance(frame, list) or len(frame) != 5:
                raise ValueError(f"Кадр {start+col+1} должен содержать пять полей.")
            path, crop, num, timing, caption = frame
            if not isinstance(path, str) or not path.strip() or not isinstance(caption, str):
                raise ValueError(f"Проверьте путь и подпись кадра {start+col+1}.")
            validate_crop(crop)
            x = PAD + col*(WIDTH+PAD)
            page.tiles.append((x, y, base/path, crop))
            pos = page.label(x, y+HEIGHT+8, f"{num}  ·  {timing} с", number, WIDTH)
            end = max(end, page.label(x, pos+4, caption, body, WIDTH))
        y = end + PAD
    page.height = y
    if y > 65000 or y*page.width > 60000000:
        raise ValueError("Лист слишком велик. Разделите кадры на несколько файлов.")
    return page


def export(page, out):
    if out.exists():
        raise FileExistsError(f"Файл уже существует. Выберите другое имя — {out}")
    with Image.new("RGB", (page.width, page.height), (246,244,240)) as sheet:
        for x,y,path,crop in page.tiles:
            with Image.open(path) as source:
                frame = ImageOps.exif_transpose(source).convert("RGB")
                region = frame.crop(box(frame.size, crop))
                sheet.paste(ImageOps.fit(region, (WIDTH, HEIGHT), Image.Resampling.LANCZOS), (x,y))
        draw = ImageDraw.Draw(sheet)
        for x,y,text,face in page.lines:
            draw.text((x,y), text, font=face, fill=(30,30,30))
        with out.open("xb") as stream:
            sheet.save(stream, format="JPEG", quality=88)


def main(args=None):
    parser = argparse.ArgumentParser(description="Раскадровка AMIRA")
    parser.add_argument("spec", type=Path, help="Файл JSON")
    parser.add_argument("--font", help="Путь к файлу шрифта")
    parser.add_argument("--check", action="store_true", help="Только расчёт, без изображений")
    opts = parser.parse_args(args)
    try:
        spec = json.loads(opts.spec.read_text(encoding="utf-8-sig"))
        page = plan(spec, opts.spec.parent, opts.font)
        name = spec.get("out")
        if not isinstance(name, str) or Path(name).suffix.lower() not in (".jpg",".jpeg"):
            raise ValueError("Укажите имя JPEG в поле out.")
        out = opts.spec.parent/name
        if opts.check:
            print(f"Кадров — {len(page.tiles)}, лист — {page.width} × {page.height} пикс. Фотографии не проверялись.")
        else:
            export(page, out)
            print(f"Сохранено — {out}")
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        parser.exit(1, f"Ошибка — {exc}\n")


if __name__ == "__main__":
    main()
