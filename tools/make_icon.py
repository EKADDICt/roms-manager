"""Draw the app icon (an original bold red "N" on a white rounded tile with a red rim)
and write assets/icon.ico (multi-size, used for the .exe), assets/icon.png (preview)
and the small PNG embedded in rom_organizer.py for the window icon.

    python tools/make_icon.py          (needs Pillow)
"""
import base64, io, sys
from pathlib import Path
from PIL import Image, ImageDraw

RED = (228, 0, 15, 255)
WHITE = (255, 255, 255, 255)
ROOT = Path(__file__).resolve().parent.parent
S = 1024  # drawn large, then scaled down for clean edges


def draw(size=S) -> Image.Image:
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    u = size / 1024
    pad, rad, rim = 40 * u, 210 * u, 64 * u
    d.rounded_rectangle([pad, pad, size - pad, size - pad], radius=rad, fill=RED)
    d.rounded_rectangle([pad + rim, pad + rim, size - pad - rim, size - pad - rim],
                        radius=rad - rim, fill=WHITE)
    # the N: two thick stems and a diagonal, all straight polygons
    x0, x1, y0, y1, w = 262 * u, 762 * u, 250 * u, 774 * u, 150 * u
    d.rectangle([x0, y0, x0 + w, y1], fill=RED)                 # left stem
    d.rectangle([x1 - w, y0, x1, y1], fill=RED)                 # right stem
    d.polygon([(x0, y0), (x0 + w, y0), (x1, y1), (x1 - w, y1)], fill=RED)  # diagonal
    return im


def main():
    big = draw()
    assets = ROOT / "assets"
    assets.mkdir(exist_ok=True)
    big.resize((256, 256), Image.LANCZOS).save(assets / "icon.png")
    big.resize((256, 256), Image.LANCZOS).save(
        assets / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64),
                                    (128, 128), (256, 256)])
    buf = io.BytesIO()
    big.resize((64, 64), Image.LANCZOS).save(buf, "PNG", optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode()
    src = ROOT / "rom_organizer.py"
    text = src.read_text(encoding="utf-8")
    start = text.index('APP_ICON_PNG = (')
    end = text.index(")\n", start) + 2
    lines = [b64[i:i + 88] for i in range(0, len(b64), 88)]
    block = "APP_ICON_PNG = (  # 64x64 PNG, base64; regenerate with tools/make_icon.py\n" + \
        "".join(f'    "{l}"\n' for l in lines) + ")\n"
    src.write_text(text[:start] + block + text[end:], encoding="utf-8")
    print(f"wrote {assets / 'icon.ico'}, {assets / 'icon.png'}, {len(b64)} base64 chars")


if __name__ == "__main__":
    sys.exit(main())
