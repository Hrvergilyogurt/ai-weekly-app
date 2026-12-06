"""管理网站用到的图片和文件（网站里写作 /_blob/<编号>），缓存在 assets/blob/<编号>.<扩展名>。

  python3 scripts/blobs.py missing <网站页面 HTML> <数据库导出目录>
      列出网站页面、数据库导出和已缓存的 JSON 文件里引用了、但 assets/blob/ 里还没有的文件编号，一行一个。
      下载回来的 JSON 里可能还引用别的文件，所以下载后要再运行一次，直到没有输出。
  python3 scripts/blobs.py add <下载好的文件>...
      把 Artifact read 下载的文件（文件名形如 <编号>.<扩展名>）放进 assets/blob/。
"""
import json, re, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "assets" / "blob"
ID = r"[A-Za-z0-9_-]{4,120}"
NAME_RE = re.compile(rf"^({ID})\.([A-Za-z0-9]{{1,8}})$")
# 文档里直接写编号（不带 /_blob/ 前缀）的字段
ID_KEYS = {"contentAsset", "rosterAsset"}
ID_PARENTS = {"pdf", "download"}


def refs_in(value, out, parent=None):
    if isinstance(value, str):
        out.update(re.findall(rf"/_blob/({ID})", value))
    elif isinstance(value, dict):
        for k, v in value.items():
            if isinstance(v, str) and re.fullmatch(ID, v) and (k in ID_KEYS or (k == "id" and parent in ID_PARENTS)):
                out.add(v)
            refs_in(v, out, k)
    elif isinstance(value, list):
        for v in value: refs_in(v, out, parent)


def cached():
    return {p.stem: p for p in CACHE.glob("*.*")}


def missing(site_html, export_dir):
    out = set(re.findall(rf"/_blob/({ID})", Path(site_html).read_text("utf-8")))
    for p in sorted(Path(export_dir).rglob("*.json")):
        try: refs_in(json.loads(p.read_text("utf-8")), out)
        except (json.JSONDecodeError, UnicodeDecodeError): print(f"警告：{p} 读不了，跳过", file=sys.stderr)
    have = cached()
    for p in have.values():
        if p.suffix == ".json":
            try: refs_in(json.loads(p.read_text("utf-8")), out)
            except (json.JSONDecodeError, UnicodeDecodeError): pass
    return sorted(out - set(have))


def add(paths):
    CACHE.mkdir(parents=True, exist_ok=True)
    n = 0
    for s in paths:
        p = Path(s)
        m = NAME_RE.match(p.name)
        if not m or not p.is_file():
            print(f"跳过 {s}：文件名应为 <编号>.<扩展名>", file=sys.stderr); continue
        for old in CACHE.glob(m.group(1) + ".*"): old.unlink()
        shutil.copyfile(p, CACHE / f"{m.group(1)}.{m.group(2).lower()}"); n += 1
    print(f"已放入 {n} 个文件")


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "missing":
        for i in missing(sys.argv[2], sys.argv[3]): print(i)
    elif len(sys.argv) >= 3 and sys.argv[1] == "add":
        add(sys.argv[2:])
    else:
        sys.exit(__doc__)
