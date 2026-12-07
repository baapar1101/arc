"""Split cat.png by content blobs so neighboring poses do not leak."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance

ROOT = Path(__file__).resolve().parents[1]
SHEET = ROOT / "assets" / "images" / "cat.png"
OUT = ROOT / "assets" / "images" / "pet"
GEN_DIR = Path(r"C:\Users\babak\.cursor\projects\d-hesabixArc\assets")

CELL_NAMES = [
    "wave",
    "laptop",
    "reading",
    "celebrate",
    "sleep",
    "calculator",
    "question",
    "desktop",
]
SIZE = 384
COLS, ROWS = 4, 2


def _scipy_label(mask: np.ndarray):
    try:
        from scipy.ndimage import label as scipy_label

        labeled, count = scipy_label(mask)
        return labeled, int(count)
    except Exception:
        return _flood_label(mask)


def _flood_label(mask: np.ndarray) -> tuple[np.ndarray, int]:
    h, w = mask.shape
    labeled = np.zeros((h, w), dtype=np.int32)
    count = 0
    for y in range(h):
        for x in range(w):
            if not mask[y, x] or labeled[y, x]:
                continue
            count += 1
            stack = [(y, x)]
            labeled[y, x] = count
            while stack:
                cy, cx = stack.pop()
                for ny in (cy - 1, cy, cy + 1):
                    for nx in (cx - 1, cx, cx + 1):
                        if ny < 0 or nx < 0 or ny >= h or nx >= w:
                            continue
                        if mask[ny, nx] and labeled[ny, nx] == 0:
                            labeled[ny, nx] = count
                            stack.append((ny, nx))
    return labeled, count


def white_to_alpha_array(im: Image.Image, threshold: int = 248) -> np.ndarray:
    arr = np.array(im.convert("RGBA"))
    rgb = arr[:, :, :3].astype(np.int16)
    mn = rgb.min(axis=2)
    mx = rgb.max(axis=2)
    white = (mn >= threshold) | ((mn >= 236) & ((mx - mn) <= 10))
    alpha = np.where(white, 0, 255).astype(np.uint8)
    near = (mn > 222) & (mn < threshold) & ~white
    fade = ((threshold - mn) * (255.0 / max(1, threshold - 222))).clip(0, 255)
    alpha = np.where(near, fade.astype(np.uint8), alpha)
    arr[:, :, 3] = alpha
    return arr


def blob_stats(labeled: np.ndarray, count: int) -> list[dict]:
    blobs = []
    for i in range(1, count + 1):
        ys, xs = np.where(labeled == i)
        if xs.size < 80:
            continue
        x0, x1 = int(xs.min()), int(xs.max()) + 1
        y0, y1 = int(ys.min()), int(ys.max()) + 1
        blobs.append(
            {
                "id": i,
                "area": int(xs.size),
                "bbox": (x0, y0, x1, y1),
                "cx": float(xs.mean()),
                "cy": float(ys.mean()),
            }
        )
    return blobs


def assign_blobs_to_cells(
    blobs: list[dict], width: int, height: int
) -> dict[int, list[dict]]:
    cw, ch = width / COLS, height / ROWS
    assigned: dict[int, list[dict]] = {i: [] for i in range(COLS * ROWS)}
    for blob in blobs:
        col = min(COLS - 1, max(0, int(blob["cx"] / cw)))
        row = min(ROWS - 1, max(0, int(blob["cy"] / ch)))
        assigned[row * COLS + col].append(blob)
    return assigned


def crop_cell(
    arr: np.ndarray,
    labeled: np.ndarray,
    blobs: list[dict],
    pad: int = 10,
) -> Image.Image:
    if not blobs:
        return Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    main = max(blobs, key=lambda b: b["area"])
    keep_ids = {main["id"]}
    for blob in blobs:
        if blob["id"] in keep_ids:
            continue
        # zzz / ? / confetti / motion lines belong to this cell already
        if blob["area"] >= 120:
            keep_ids.add(blob["id"])
    mask = np.isin(labeled, list(keep_ids))
    ys, xs = np.where(mask)
    x0 = max(0, int(xs.min()) - pad)
    y0 = max(0, int(ys.min()) - pad)
    x1 = min(arr.shape[1], int(xs.max()) + 1 + pad)
    y1 = min(arr.shape[0], int(ys.max()) + 1 + pad)
    out = arr[y0:y1, x0:x1].copy()
    local = mask[y0:y1, x0:x1]
    out[:, :, 3] = np.where(local, out[:, :, 3], 0)
    return Image.fromarray(out, "RGBA")


def to_square(im: Image.Image, size: int = SIZE) -> Image.Image:
    w, h = im.size
    side = max(w, h, 1)
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    canvas.paste(im, ((side - w) // 2, (side - h) // 2), im)
    return canvas.resize((size, size), Image.Resampling.LANCZOS)


def save_png(im: Image.Image, name: str) -> None:
    im.save(OUT / f"{name}.png", "PNG")


def bounce(im: Image.Image, dy: int) -> Image.Image:
    canvas = Image.new("RGBA", im.size, (0, 0, 0, 0))
    canvas.paste(im, (0, dy), im)
    return canvas


def gif_from(frames: list[Image.Image], name: str, duration: int) -> None:
    if not frames:
        return
    rgba = [fr.convert("RGBA") for fr in frames]
    rgba[0].save(
        OUT / f"{name}.gif",
        save_all=True,
        append_images=rgba[1:],
        duration=duration,
        loop=0,
        disposal=2,
        transparency=0,
    )


def process_generated(src: Path, name: str) -> Image.Image | None:
    if not src.exists():
        return None
    arr = white_to_alpha_array(Image.open(src), threshold=246)
    im = Image.fromarray(arr, "RGBA")
    bbox = im.getbbox()
    if bbox:
        im = im.crop(bbox)
    im = to_square(im)
    save_png(im, name)
    return im


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    sheet = Image.open(SHEET)
    arr = white_to_alpha_array(sheet)
    mask = arr[:, :, 3] > 28
    labeled, count = _scipy_label(mask)
    blobs = blob_stats(labeled, count)
    grouped = assign_blobs_to_cells(blobs, arr.shape[1], arr.shape[0])
    sprites: dict[str, Image.Image] = {}
    for i, name in enumerate(CELL_NAMES):
        cell_blobs = grouped.get(i, [])
        cropped = crop_cell(arr, labeled, cell_blobs)
        sprite = to_square(cropped)
        save_png(sprite, name)
        sprites[name] = sprite
        areas = sorted((b["area"] for b in cell_blobs), reverse=True)
        print(f"{name}: blobs={len(cell_blobs)} areas={areas[:4]}")

    extras = {
        "blocked": GEN_DIR / "cat_blocked.jpg",
        "waiting": GEN_DIR / "cat_waiting.jpg",
        "wave2": GEN_DIR / "cat_wave2.jpg",
        "typing2": GEN_DIR / "cat_typing2.jpg",
    }
    for name, path in extras.items():
        im = process_generated(path, name)
        if im is not None:
            sprites[name] = im

    if "blocked" not in sprites:
        sad = sprites["question"].copy()
        sad = ImageEnhance.Color(sad).enhance(0.7)
        sprites["blocked"] = sad
        save_png(sad, "blocked")

    idle = [
        sprites["wave"],
        bounce(sprites["wave"], -6),
        sprites["reading"],
        sprites["sleep"],
    ]
    running = [
        sprites["laptop"],
        bounce(sprites["laptop"], -4),
        sprites["calculator"],
        sprites["desktop"],
    ]
    ready = [
        sprites["celebrate"],
        bounce(sprites["celebrate"], -8),
        sprites["wave"],
    ]
    needs = [
        sprites.get("waiting", sprites["question"]),
        sprites["question"],
        bounce(sprites["question"], -5),
    ]
    blocked = [
        sprites["blocked"],
        bounce(sprites["blocked"], 3),
    ]
    gif_from(idle, "idle", 640)
    gif_from(running, "running", 320)
    gif_from(ready, "ready", 360)
    gif_from(needs, "needs_input", 440)
    gif_from(blocked, "blocked", 500)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
