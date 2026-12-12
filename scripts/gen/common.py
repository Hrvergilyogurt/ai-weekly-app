"""内容生成公共工具：北京时间格式、既有数据读取、Schema 校验、原子写入与 blob 存储。"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
BLOB_DIR = ROOT / "assets" / "blob"
GEN_DIR = Path(__file__).resolve().parent
SPECS_DIR = GEN_DIR / "specs"
SCHEMAS_DIR = GEN_DIR / "schemas"

BJ_TZ = dt.timezone(dt.timedelta(hours=8))
WEEKDAYS_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

GENERATOR_BY = "AI商业周刊（自动采编）"

EDITORIAL_SYSTEM_PROMPT = """你是《AI商业周刊》的资深财经与科技产业编辑。
写作原则：
1. 事实与数字严守证据：只引用提供的检索资料或既有档案中的事实与数字，绝不编造链接、报价、财报数字或人物引语。
2. 克制、克扣废话的财经新闻体：像《经济学人》中文版或《晚点 LatePost》的数据简报，少用感叹号和营销修辞，直接讲「发生了什么」「为什么重要」「接下来看什么」。
3. 来源标注规范：每条来源必须包含 label、url、level；label 统一格式为「机构：标题（YYYY-MM-DD）」；level 必须从「企业披露」「第三方可核实」「第三方估算」「本刊推算」「媒体转述」中精确五选一；url 必须使用检索到的真实 https:// 链接。
4. 中文数字与标点自然、准确，时间均换算为北京时间或明确注明美东时间。
5. 严格遵守输出 JSON 结构，不要输出任何额外解释。"""


def now_bj() -> dt.datetime:
    return dt.datetime.now(BJ_TZ)


def parse_day(day_str: str | None = None) -> dt.date:
    if not day_str:
        return now_bj().date()
    return dt.date.fromisoformat(day_str)


def weekday_cn(d: dt.date) -> str:
    return WEEKDAYS_CN[d.weekday()]


def fmt_date_cn(d: dt.date) -> str:
    return f"{d.year}年{d.month}月{d.day}日"


def fmt_asof_bj(ts: dt.datetime | None = None) -> str:
    t = ts or now_bj()
    return f"北京时间 {t.month} 月 {t.day} 日 {t.hour:02d}:{t.minute:02d}"


def fmt_asof_full_bj(ts: dt.datetime | None = None) -> str:
    t = ts or now_bj()
    return f"北京时间 {t.year} 年 {t.month} 月 {t.day} 日 {t.hour:02d}:{t.minute:02d}"


def iso_utc(ts: dt.datetime | None = None) -> str:
    t = (ts or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc)
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def iso_bj(ts: dt.datetime | None = None) -> str:
    t = ts or now_bj()
    return t.strftime("%Y-%m-%dT%H:%M:%S+08:00")


def load_spec(name: str) -> str:
    p = SPECS_DIR / f"{name}.md"
    return p.read_text("utf-8") if p.exists() else ""


def load_schema(name: str) -> dict[str, Any]:
    return json.loads((SCHEMAS_DIR / f"{name}.json").read_text("utf-8"))


def list_docs(collection: str) -> list[Path]:
    d = DATA_DIR / collection
    if not d.exists():
        return []
    return sorted(d.glob("*.json"))


def load_recent_docs(collection: str, n: int = 3) -> list[dict[str, Any]]:
    paths = list_docs(collection)[-n:]
    return [json.loads(p.read_text("utf-8")) for p in paths]


def latest_issue_meta() -> dict[str, Any] | None:
    paths = list_docs("issues")
    if not paths:
        return None
    return json.loads(paths[-1].read_text("utf-8"))


def store_blob(data: bytes, ext: str) -> tuple[str, str]:
    """将字节内容按 MD5 写入 assets/blob/<md5>.<ext>，返回 (blob_id, '/_blob/<md5>')。"""
    ext = ext.lstrip(".").lower()
    blob_id = hashlib.md5(data).hexdigest()
    BLOB_DIR.mkdir(parents=True, exist_ok=True)
    target = BLOB_DIR / f"{blob_id}.{ext}"
    if not target.exists():
        target.write_bytes(data)
    return blob_id, f"/_blob/{blob_id}"


def save_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(path)


def validate_against_schema(schema_name: str, doc: Any) -> list[str]:
    schema = load_schema(schema_name)
    validator = Draft202012Validator(schema)
    errs = []
    for err in sorted(validator.iter_errors(doc), key=lambda e: list(e.path)):
        loc = ".".join(str(x) for x in err.path) or "<root>"
        errs.append(f"{loc}: {err.message}")
    return errs


def normalize_url_https(url: str) -> str:
    url = (url or "").strip()
    if url.startswith("http://"):
        return "https://" + url[len("http://") :]
    return url


def check_sources(srcs: list[dict[str, Any]], require_https: bool = False) -> list[str]:
    errs: list[str] = []
    valid_levels = {"企业披露", "第三方可核实", "第三方估算", "本刊推算", "媒体转述"}
    for idx, s in enumerate(srcs):
        if not isinstance(s, dict):
            errs.append(f"src[{idx}] 不是对象")
            continue
        url = (s.get("url") or "").strip()
        if require_https and not url.startswith("https://"):
            errs.append(f"src[{idx}].url 必须以 https:// 开头: {url}")
        elif not re.match(r"^https?://", url):
            errs.append(f"src[{idx}].url 无效: {url}")
        if s.get("level") not in valid_levels:
            errs.append(f"src[{idx}].level 非法: {s.get('level')}")
        if not (s.get("label") or "").strip():
            errs.append(f"src[{idx}].label 为空")
    return errs
