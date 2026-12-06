"""生成 App 图标（主屏幕图标、启动图标、网页小图标），输出到 assets/icons/。

只在想换图标样式时运行一次：python3 scripts/make_icons.py
需要 Pillow（pip install pillow）和 assets/mast-subset.ttf（报头字体子集）。
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONT = ROOT / "assets" / "mast-subset.ttf"
OUT = ROOT / "assets" / "icons"
BAND, ACCENT, MARKER, FG = (20, 33, 29), (79, 196, 161), (255, 226, 77), (233, 239, 234)
SCALE = 4  # 先画 4 倍大再缩小，边缘更平滑


def draw(size, safe, rounded=False):
    big = size * SCALE
    img = Image.new("RGBA", (big, big), BAND + (255,))
    d = ImageDraw.Draw(img)
    box = big * safe
    top = (big - box) / 2
    ai = ImageFont.truetype(str(FONT), int(box * 0.56))
    sub = ImageFont.truetype(str(FONT), int(box * 0.205))
    ab = d.textbbox((0, 0), "AI", font=ai)
    aw = ab[2] - ab[0]
    d.text(((big - aw) / 2 - ab[0], top + box * 0.02 - ab[1]), "AI", font=ai, fill=ACCENT)
    a_bottom = top + box * 0.02 + (ab[3] - ab[1])
    bar_h = box * 0.045
    bar_y = a_bottom + box * 0.06
    bar_w = box * 0.62
    d.rounded_rectangle(((big - bar_w) / 2, bar_y, (big + bar_w) / 2, bar_y + bar_h), radius=bar_h / 2, fill=MARKER)
    sb = d.textbbox((0, 0), "商业周刊", font=sub)
    sw = sb[2] - sb[0]
    d.text(((big - sw) / 2 - sb[0], bar_y + bar_h + box * 0.07 - sb[1]), "商业周刊", font=sub, fill=FG)
    img = img.resize((size, size), Image.LANCZOS)
    if rounded:
        mask = Image.new("L", (size * SCALE, size * SCALE), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, size * SCALE - 1, size * SCALE - 1), radius=size * SCALE * 0.18, fill=255)
        img.putalpha(mask.resize((size, size), Image.LANCZOS))
    return img


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    draw(192, 0.78).save(OUT / "icon-192.png", optimize=True)
    draw(512, 0.78).save(OUT / "icon-512.png", optimize=True)
    draw(512, 0.62).save(OUT / "maskable-512.png", optimize=True)
    draw(180, 0.74).convert("RGB").save(OUT / "apple-touch-icon.png", optimize=True)
    draw(48, 0.9, rounded=True).save(OUT / "favicon-48.png", optimize=True)
    print("图标已生成：", ", ".join(sorted(p.name for p in OUT.glob("*.png"))))


if __name__ == "__main__":
    main()
