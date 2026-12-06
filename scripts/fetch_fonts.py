"""把网站用到的网络字体下载到 assets/fonts/，让 App 不再依赖 Google Fonts（大陆经常连不上）。

只在网站换字体时运行一次：python3 scripts/fetch_fonts.py
- 标题字体 Noto Serif SC（700、900）和数据字体 IBM Plex Mono（400、500、600）：
  按 Google 的切片原样保存，手机只下载页面上实际用到的字所在的切片。
- 正文字体 Noto Sans SC 不下载：手机自带的中文黑体（苹方、思源黑体）效果相同，还省流量。
- 报头「AI商业周刊」用的 ZCOOL 字体另有子集 assets/mast-subset.woff2，不在这里。
"""
import re, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "fonts"
CSS_URL = "https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=Noto+Serif+SC:wght@700;900&display=swap"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"


def get(url, dest=None):
    cmd = ["curl", "-sS", "--fail", "--retry", "3", "-A", UA, url]
    if dest: cmd += ["-o", str(dest)]
    return subprocess.run(cmd, check=True, capture_output=not dest, text=not dest).stdout


def compact(css):
    """同一个切片文件（可变字体）在 700、900 两个字重里各写了一遍，合并成一条 font-weight: 700 900，样式表小一半。"""
    rules = {}
    for block in re.findall(r"@font-face\s*{([^}]*)}", css):
        f = dict((k.strip(), v.strip()) for k, v in (x.split(":", 1) for x in block.split(";") if ":" in x))
        src = re.sub(r"url\(https://fonts\.gstatic\.com/[^)]*/([^/)]+\.woff2)\)", r"url(fonts/\1)", f["src"])
        key = (f["font-family"], f.get("font-style", "normal"), src, f.get("unicode-range", ""))
        rules.setdefault(key, set()).add(int(f["font-weight"]))
    out = []
    for (fam, style, src, rng), ws in rules.items():
        w = str(min(ws)) if len(ws) == 1 else f"{min(ws)} {max(ws)}"
        out.append(f"@font-face{{font-family:{fam};font-style:{style};font-weight:{w};font-display:swap;src:{src};unicode-range:{rng.replace(', ', ',')}}}")
    return "".join(out)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    css = get(CSS_URL)
    urls = sorted(set(re.findall(r"url\((https://fonts\.gstatic\.com/[^)]+\.woff2)\)", css)))
    if not urls: raise SystemExit("没拿到字体列表")
    keep = set()
    for u in urls:
        name = u.rsplit("/", 1)[1]
        keep.add(name)
        if not (OUT / name).exists(): get(u, OUT / name)
    for p in OUT.glob("*.woff2"):
        if p.name not in keep: p.unlink()
    css = compact(css)
    (OUT / "fonts.css").write_text(css, "utf-8")
    size = sum(p.stat().st_size for p in OUT.glob("*.woff2"))
    print(f"字体已下载：{len(keep)} 个切片，共 {size / 1048576:.1f}MB；样式表 {len(css) // 1024}KB")


if __name__ == "__main__":
    main()
