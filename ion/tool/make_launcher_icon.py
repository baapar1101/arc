"""Build a tightly cropped Ion launcher icon from assets/brand/ion.png."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "assets" / "brand" / "ion.png"
OUT = ROOT / "assets" / "brand" / "ion_launcher.png"
SIZE = 1024
# Fill most of the adaptive-icon safe zone so the robot reads large on the home screen.
FILL = 0.86
BG = (8, 10, 22, 255)


def content_bbox(im: Image.Image) -> tuple[int, int, int, int]:
    px = im.load()
    width, height = im.size
    minx, miny, maxx, maxy = width, height, 0, 0
    found = False
    for y in range(height):
        for x in range(width):
            r, g, b, a = px[x, y]
            if a > 20 and (r + g + b) > 40:
                found = True
                minx = min(minx, x)
                miny = min(miny, y)
                maxx = max(maxx, x)
                maxy = max(maxy, y)
    if not found:
        bbox = im.getbbox()
        if bbox is None:
            raise SystemExit("ion.png has no visible pixels")
        return bbox
    return minx, miny, maxx + 1, maxy + 1


def main() -> None:
    src = Image.open(SRC).convert("RGBA")
    box = content_bbox(src)
    cropped = src.crop(box)
    print("source", src.size, "content", box, "cropped", cropped.size)

    canvas = Image.new("RGBA", (SIZE, SIZE), BG)
    scale = min(SIZE / cropped.width, SIZE / cropped.height) * FILL
    new_size = (max(1, int(cropped.width * scale)), max(1, int(cropped.height * scale)))
    logo = cropped.resize(new_size, Image.Resampling.LANCZOS)
    x = (SIZE - logo.width) // 2
    y = (SIZE - logo.height) // 2
    canvas.alpha_composite(logo, (x, y))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(OUT, "PNG")
    print("wrote", OUT, canvas.size)


if __name__ == "__main__":
    main()
