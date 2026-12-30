"""从已构建的 docs/ 目录同步《AI商业周刊》独立安卓客户端离线种子资源，并按需生成应用图标。

输出内容（android/app/src/main/assets/seed/，已加入 .gitignore，不入库 Git）：
  - feed.json 与全部 7 个 feed/<collection>.<hash>.json
  - blobs.json（复刻 scripts/build.py 的 blob_map 与 issue_pdf_map，含 SVG 排版覆盖）
  - _blob/：全部 SVG 与非 PDF 位图 + 最新一期正刊 contentAsset JSON + 独角兽名录 rosterAsset JSON
  - 交互专区与共享离线资源：reading/、compute-tracker/、regulation/、research-library/、errata/、fonts/、icons/
同步字体（入库版本受控）：
  - assets/mast-subset.ttf -> android/app/src/main/res/font/mast_subset.ttf
按需生成自适应图标（--icons 或图标缺失时）：
  - android/app/src/main/res/mipmap-{mdpi,hdpi,xhdpi,xxhdpi,xxxhdpi}/ic_launcher*.png

用法：
  python3 scripts/sync_android_seed.py          # 同步离线种子（缺图标时自动生成）
  python3 scripts/sync_android_seed.py --icons  # 强制重新生成启动图标
  python3 scripts/sync_android_seed.py --check  # 仅校验离线种子完整性与零外部 CDN 引用
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
ASSETS = ROOT / "assets"
ANDROID_RES = ROOT / "android" / "app" / "src" / "main" / "res"
SEED = ROOT / "android" / "app" / "src" / "main" / "assets" / "seed"

# 与 scripts/make_icons.py 保持一致的报刊配色
BAND = (20, 33, 29)
ACCENT = (79, 196, 161)
MARKER = (255, 226, 77)
FG = (233, 239, 234)

DESKS = ["reading", "compute-tracker", "regulation", "research-library", "errata", "fonts", "icons"]
IMAGE_EXTS = {".svg", ".jpg", ".jpeg", ".png", ".webp"}

DENSITIES = [
    ("mipmap-mdpi", 48, 108),
    ("mipmap-hdpi", 72, 162),
    ("mipmap-xhdpi", 96, 216),
    ("mipmap-xxhdpi", 144, 324),
    ("mipmap-xxxhdpi", 192, 432),
]

BANNED_CDN_PATTERNS = ("fonts.googleapis.com", "fonts.gstatic.com")


def build_blob_map(feed_issues: list[dict]) -> dict[str, str]:
    """复刻 scripts/build.py 的 blob_map() 与 issue_pdf_map() 逻辑。"""
    files = {p.stem: p.name for p in sorted((ASSETS / "blob").glob("*.*"))}
    overrides = ASSETS / "chart-layouts.json"
    if overrides.exists():
        for source, variant in json.loads(overrides.read_text("utf-8")).items():
            if any(files.get(i) != i + ".svg" for i in (source, variant)):
                raise ValueError(f"Missing SVG layout variant: {source} -> {variant}")
            files[source] = files[variant]
    for d in feed_issues:
        data = d.get("data") or {}
        pdf = data.get("pdf") or {}
        pid = pdf.get("id") or ""
        pname = pdf.get("name") or ""
        if not pid and isinstance(pdf.get("url"), str) and pdf["url"].startswith("/_blob/"):
            pid = pdf["url"].split("/_blob/", 1)[1]
        if pid and pname and pname.endswith(".pdf") and "/" not in pname and "\\" not in pname:
            if pid in files:
                files[pid] = f"pdf/{pname}"
    return files


def copy_if_changed(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    new_bytes = src.read_bytes()
    if dst.exists() and dst.read_bytes() == new_bytes:
        return
    dst.write_bytes(new_bytes)


def draw_brand_mark(size: int, safe: float, background: tuple[int, int, int, int], mask_shape: str | None = None):
    from PIL import Image, ImageDraw, ImageFont

    font_path = ASSETS / "mast-subset.ttf"
    scale = 4
    big = size * scale
    img = Image.new("RGBA", (big, big), background)
    d = ImageDraw.Draw(img)
    box = big * safe
    top = (big - box) / 2
    ai_font = ImageFont.truetype(str(font_path), int(box * 0.56))
    sub_font = ImageFont.truetype(str(font_path), int(box * 0.205))

    ab = d.textbbox((0, 0), "AI", font=ai_font)
    aw = ab[2] - ab[0]
    ah = ab[3] - ab[1]
    d.text(((big - aw) / 2 - ab[0], top + box * 0.02 - ab[1]), "AI", font=ai_font, fill=ACCENT + (255,))

    bar_h = box * 0.048
    bar_y = top + box * 0.02 + ah + box * 0.065
    bar_w = box * 0.62
    d.rounded_rectangle(
        ((big - bar_w) / 2, bar_y, (big + bar_w) / 2, bar_y + bar_h),
        radius=bar_h / 2,
        fill=MARKER + (255,),
    )

    sb = d.textbbox((0, 0), "商业周刊", font=sub_font)
    sw = sb[2] - sb[0]
    d.text(
        ((big - sw) / 2 - sb[0], bar_y + bar_h + box * 0.075 - sb[1]),
        "商业周刊",
        font=sub_font,
        fill=FG + (255,),
    )

    img = img.resize((size, size), Image.LANCZOS)
    if mask_shape == "rounded":
        mask = Image.new("L", (big, big), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, big - 1, big - 1), radius=big * 0.18, fill=255)
        img.putalpha(mask.resize((size, size), Image.LANCZOS))
    elif mask_shape == "circle":
        mask = Image.new("L", (big, big), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, big - 1, big - 1), fill=255)
        img.putalpha(mask.resize((size, size), Image.LANCZOS))
    return img


def generate_icons(force: bool = False) -> bool:
    """生成 Android Adaptive Icon 前景图与兼容旧版图标。返回是否实际生成了文件。"""
    needed = []
    for folder, _, _ in DENSITIES:
        d = ANDROID_RES / folder
        needed.extend([d / "ic_launcher.png", d / "ic_launcher_round.png", d / "ic_launcher_foreground.png"])
    if not force and all(p.exists() for p in needed):
        return False

    for folder, legacy_px, fg_px in DENSITIES:
        out_dir = ANDROID_RES / folder
        out_dir.mkdir(parents=True, exist_ok=True)
        draw_brand_mark(fg_px, safe=0.58, background=(0, 0, 0, 0)).save(out_dir / "ic_launcher_foreground.png", optimize=True)
        draw_brand_mark(legacy_px, safe=0.74, background=BAND + (255,), mask_shape="rounded").save(out_dir / "ic_launcher.png", optimize=True)
        draw_brand_mark(legacy_px, safe=0.68, background=BAND + (255,), mask_shape="circle").save(out_dir / "ic_launcher_round.png", optimize=True)
    return True


def sync_seed(force_icons: bool = False) -> None:
    if not (DOCS / "feed.json").exists():
        raise SystemExit(f"缺少 {DOCS / 'feed.json'}，请先运行 python3 scripts/build.py")

    feed_index = json.loads((DOCS / "feed.json").read_text("utf-8"))
    files_map: dict[str, str] = feed_index["files"]

    issues_docs = json.loads((DOCS / files_map["issues"]).read_text("utf-8"))
    sitedata_docs = json.loads((DOCS / files_map["sitedata"]).read_text("utf-8"))
    blobs = build_blob_map(issues_docs)

    if SEED.exists():
        shutil.rmtree(SEED)
    SEED.mkdir(parents=True, exist_ok=True)

    # 1. feed.json & blobs.json
    shutil.copy2(DOCS / "feed.json", SEED / "feed.json")
    (SEED / "blobs.json").write_text(
        json.dumps(blobs, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
        "utf-8",
    )

    # 2. All 7 feed/*.json collections
    for rel in sorted(files_map.values()):
        src = DOCS / rel
        dst = SEED / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)

    # 3. _blob/: all SVGs/images + latest issue contentAsset JSON + unicorn rosterAsset JSON
    seed_blob = SEED / "_blob"
    seed_blob.mkdir(parents=True, exist_ok=True)
    for src in sorted((DOCS / "_blob").iterdir()):
        if src.is_file() and src.suffix.lower() in IMAGE_EXTS:
            shutil.copy2(src, seed_blob / src.name)

    json_blobs_to_pack: set[str] = set()
    if issues_docs:
        latest_ca = (issues_docs[0].get("data") or {}).get("contentAsset")
        if isinstance(latest_ca, str) and latest_ca:
            json_blobs_to_pack.add(latest_ca)
    for sd in sitedata_docs:
        if sd.get("id") == "unicorns":
            ra = (sd.get("data") or {}).get("rosterAsset")
            if isinstance(ra, str) and ra:
                json_blobs_to_pack.add(ra)

    for bid in sorted(json_blobs_to_pack):
        src = DOCS / "_blob" / f"{bid}.json"
        if not src.exists():
            raise SystemExit(f"缺少核心 JSON blob：{src}")
        shutil.copy2(src, seed_blob / src.name)

    # 4. Interactive sub-desks & local fonts/icons
    for desk in DESKS:
        src = DOCS / desk
        if src.exists():
            shutil.copytree(src, SEED / desk)

    # 5. Masthead font subset into res/font/
    mast_src = ASSETS / "mast-subset.ttf"
    if mast_src.exists():
        copy_if_changed(mast_src, ANDROID_RES / "font" / "mast_subset.ttf")

    # 6. Launcher icons
    generated = generate_icons(force=force_icons)
    ok, msg = check_seed()
    if not ok:
        raise SystemExit(f"离线种子校验失败：{msg}")
    icon_note = "；已重新生成应用图标" if generated else ""
    print(f"Android 离线种子同步完成：{msg}{icon_note}")


def check_seed() -> tuple[bool, str]:
    if not SEED.exists():
        return False, f"种子目录不存在：{SEED}"

    for required in ("feed.json", "blobs.json"):
        p = SEED / required
        if not p.exists():
            return False, f"缺少 {required}"
        json.loads(p.read_text("utf-8"))

    feed_index = json.loads((SEED / "feed.json").read_text("utf-8"))
    files_map: dict[str, str] = feed_index.get("files") or {}
    if len(files_map) < 7:
        return False, f"feed.json 集合数不足：{len(files_map)}"

    for col, rel in files_map.items():
        p = SEED / rel
        if not p.exists():
            return False, f"缺少集合文件 {col}: {rel}"
        json.loads(p.read_text("utf-8"))

    # Verify latest issue & unicorn roster JSON exist and parse
    issues_docs = json.loads((SEED / files_map["issues"]).read_text("utf-8"))
    if issues_docs:
        latest_ca = (issues_docs[0].get("data") or {}).get("contentAsset")
        ca_path = SEED / "_blob" / f"{latest_ca}.json"
        if not ca_path.exists():
            return False, f"缺少最新正刊 JSON: {ca_path.name}"
        json.loads(ca_path.read_text("utf-8"))

    sitedata_docs = json.loads((SEED / files_map["sitedata"]).read_text("utf-8"))
    for sd in sitedata_docs:
        if sd.get("id") == "unicorns":
            ra = (sd.get("data") or {}).get("rosterAsset")
            ra_path = SEED / "_blob" / f"{ra}.json"
            if not ra_path.exists():
                return False, f"缺少独角兽名录 JSON: {ra_path.name}"
            json.loads(ra_path.read_text("utf-8"))

    # Verify zero PDFs bundled in seed
    pdfs = list(SEED.rglob("*.pdf"))
    if pdfs:
        return False, f"种子中不应包含 PDF 文件：{[str(p.relative_to(SEED)) for p in pdfs]}"

    # Verify required sub-desk directories
    for desk in ("reading", "compute-tracker", "regulation", "research-library", "errata"):
        if not (SEED / desk).exists():
            return False, f"缺少交互专区目录：{desk}"

    # Verify zero banned external font CDN references in HTML
    for html_file in sorted(SEED.rglob("*.html")):
        txt = html_file.read_text("utf-8", errors="ignore")
        for pat in BANNED_CDN_PATTERNS:
            if pat in txt:
                return False, f"发现外部字体 CDN 引用 ({pat})：{html_file.relative_to(SEED)}"

    all_files = [p for p in SEED.rglob("*") if p.is_file()]
    total_bytes = sum(p.stat().st_size for p in all_files)
    svg_count = sum(1 for p in (SEED / "_blob").glob("*.svg"))
    rev = feed_index.get("rev", "")
    latest = feed_index.get("latest", "")
    return True, f"rev={rev}, latest={latest}, files={len(all_files)}, svgs={svg_count}, size={total_bytes / 1024 / 1024:.2f} MB"


def main() -> None:
    parser = argparse.ArgumentParser(description="同步《AI商业周刊》Android 离线种子资源")
    parser.add_argument("--check", action="store_true", help="仅校验现有 seed 目录完整性")
    parser.add_argument("--icons", action="store_true", help="强制重新生成 Android 启动图标")
    args = parser.parse_args()

    if args.check:
        ok, msg = check_seed()
        if not ok:
            print(f"校验失败：{msg}", file=sys.stderr)
            sys.exit(1)
        print(f"Android 离线种子校验通过：{msg}")
        return

    sync_seed(force_icons=args.icons)


if __name__ == "__main__":
    main()
