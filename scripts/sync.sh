#!/usr/bin/env bash
# 把网站的最新页面和数据库导出放进仓库，重新构建 App，有变化才提交并推送。
# 用法：bash scripts/sync.sh <网站页面 HTML 路径> <数据库导出目录>
# 运行前先用 scripts/blobs.py 把新的图片和文件补齐（见 README「每天怎么同步」）。
set -euo pipefail
SITE_HTML=${1:?缺少网站页面 HTML 路径}
EXPORT_DIR=${2:?缺少数据库导出目录}
cd "$(dirname "$0")/.."
COLLECTIONS="briefs weekly issues specials sitedata charts dcharts votes dvotes"
grep -q 'window.__aiwStore' "$SITE_HTML" || { echo "错误：$SITE_HTML 不像是 AI商业周刊网站页面" >&2; exit 1; }
[ -n "$(find "$EXPORT_DIR/briefs" -maxdepth 1 -name '*.json' 2>/dev/null | head -1)" ] || { echo "错误：$EXPORT_DIR/briefs 里没有简报" >&2; exit 1; }
[ "$(realpath "$SITE_HTML")" = "$(realpath source/site.html)" ] || cp "$SITE_HTML" source/site.html
[ "$(realpath "$EXPORT_DIR")" != "$(realpath data)" ] || { echo "错误：导出目录不能是仓库里的 data/，请先导出到别的空目录" >&2; exit 1; }
for c in $COLLECTIONS; do
  # 没导出的集合保留上次的数据，免得某次导出失败把内容清空
  [ -d "$EXPORT_DIR/$c" ] || { echo "提示：没有 $c 的导出，沿用上次的数据"; continue; }
  rm -rf "data/$c"; mkdir -p "data/$c"
  find "$EXPORT_DIR/$c" -maxdepth 1 -name '*.json' -exec cp {} "data/$c/" \;
done
left=$(python3 scripts/blobs.py missing source/site.html data | wc -l)
[ "$left" -eq 0 ] || echo "警告：还有 $left 个网站文件没下载（python3 scripts/blobs.py missing source/site.html data 查看）" >&2
python3 scripts/build.py
python3 -I - <<'PY'
import json
index = json.load(open("docs/feed.json", encoding="utf-8"))
briefs = json.load(open("docs/" + index["files"]["briefs"], encoding="utf-8"))
assert briefs and index["latest"], "没有简报数据"
html = open("docs/index.html", encoding="utf-8").read()
assert "manifest.webmanifest" in html and "window.__aiwBlobs=" in html and "@font-face" in html, "index.html 缺少 App 外壳"
assert "fonts.googleapis.com" not in html, "index.html 里还有 Google Fonts"
print("自检通过：最新简报", index["latest"])
PY
git add -A
if git diff --cached --quiet; then echo "没有变化，不提交"; exit 0; fi
latest=$(python3 -I -c 'import json;print(json.load(open("docs/feed.json",encoding="utf-8"))["latest"])')
git commit -q -m "同步网站：简报至 ${latest}"
branch=$(git rev-parse --abbrev-ref HEAD)
for wait in 0 2 4 8 16; do sleep "$wait"
  if git -c push.negotiate=true push -u origin "$branch"; then echo "已推送：简报至 ${latest}"; exit 0; fi
done
echo "错误：推送失败" >&2; exit 1
