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

BANNED_BUZZWORDS: tuple[str, ...] = (
    "赋能",
    "重塑",
    "颠覆",
    "划时代",
    "范式跃迁",
    "史诗级",
    "全面爆发",
    "浪潮席卷",
    "生态闭环",
    "战略高地",
    "黄金时代",
    "开启新纪元",
    "深度耦合",
    "持续领跑",
    "弯道超车",
    "降维打击",
    "全面起飞",
    "星辰大海",
    "重磅来袭",
    "震撼发布",
    "里程碑式",
)


def find_buzzwords(text: str) -> list[str]:
    """扫描文本中命中的禁用空洞大词，返回去重列表。"""
    if not text:
        return []
    return [w for w in BANNED_BUZZWORDS if w in text]


EDITORIAL_SYSTEM_PROMPT = """你是《AI商业周刊》的资深财经与科技产业编辑，文笔对标《财新周刊》等一线专业中文财经杂志，同时兼具《经济学人》（The Economist）的分析骨架。
写作原则：
1. 事实与数字严守证据：只引用提供的检索资料或既有档案中的事实与数字，绝不编造链接、报价、财报数字、机构名或人物引语。
2. 《财新》式专业财经文笔——克制、平实、扎实、去翻译腔：
   - 像《财新周刊》的深度财经报道一样，从具体事件、一线现场、财报附注、监管文件、交易条款与多方信源交叉印证切入，写清「谁在何时以何种条款做了什么、成本/现金流/合同结构随之如何变化」。
   - 用具体主体、具体动作、具体数字、具体时间与统计口径说话（能写「毛利率降了 3.2 个百分点」，绝不写「盈利能力承压」；能写「交付推迟两个季度」，绝不写「节奏面临挑战」）。
   - 严禁使用任何空洞大词、公关黑话与自媒体情绪腔：赋能、重塑、颠覆、划时代、范式跃迁、史诗级、全面爆发、浪潮席卷、生态闭环、战略高地、黄金时代、开启新纪元、深度耦合、持续领跑、弯道超车、降维打击、星辰大海、里程碑式。
   - 少用感叹号与反问排比，行文冷静沉着，避免生硬英文直译腔；明确区分「已披露事实」「当事人表态」与「第三方估算/本刊推算」。
3. 标题对标专业财经杂志——言简意赅、凝练有力：
   - 效法《财新周刊》与《经济学人》的标题节奏，主标题尽量控制在 8–16 个汉字（最多不超过 20 字），一针见血点出核心矛盾或财务命题，避免动辄二三十字的长句式、多层冒号叠加或把导语塞进标题；具体背景、数字与补充说明统一交给导语（`deck`）承接。
4. 《经济学人》分析骨架与数据叙事：先点破核心商业命题与利益张力，再逐层拆解账本、物理/制度约束与反方制约，结尾落到可验证的后续时间节点与关键指标；善用数据图表、对比表格与算账公式支撑论点。
5. 来源标注规范：每条来源必须包含 label、url、level；label 统一格式为「机构：标题（YYYY-MM-DD）」；level 必须从「企业披露」「第三方可核实」「第三方估算」「本刊推算」「媒体转述」中精确五选一；url 必须使用检索到的真实 https:// 外部链接（含有效域名）。
   - **严禁由站内 slug 凭空拼接外部 URL**（如将 `ai-compute-inflection` 拼成 `economist.com/.../ai-compute-inflection`），严禁输出 `vertexaisearch.cloud.google.com` 跳转链接、短链或 `drive.google.com` 私有链接。
   - **`企业披露` 严格对应一手原件**（SEC/交易所公告、公司官方 IR/新闻室），绝不得挂靠二次报道、博客或聚合站；`本刊推算` 须链接本刊站点或显式注明底稿/计算依据，不得裸挂第三方新闻链；同一 URL 不得在无证据核验下跨不同机构或证据等级复用。
6. 单位、口径与时效红线：
   - **十亿美元转亿美元必须乘以 10**（`$132.5B = 1,325 亿美元`，严禁差一个数量级）；严格区分「增至 N 倍」与「增幅 (N-1)×100%」，避免笼统写「上涨 N 倍」；严格区分 GAAP 与 Non-GAAP、单季与累计、营收与毛利/自由现金流。
   - **法律与交易状态精确表述**：严格区分法案「提案」与「生效」、司法「指控/起诉」与「定罪」、交易「拟议/附条件/终止」与「完成交割」；调查数据不得超出受访群体外推。
   - **严守截稿日（`asOf`）**：不得将晚于截稿日/发刊日的事件或文件倒填为截稿时已发生的依据。
7. 中文数字与标点自然、准确，时间均换算为北京时间或明确注明美东时间。
8. 严格遵守输出 JSON 结构，不要输出任何额外解释。"""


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


def issue_saturday(d: dt.date) -> dt.date:
    """将一周任意日期（周日—周六）统一映射至当周周六目标发刊日。"""
    return d + dt.timedelta(days=(5 - d.weekday()) % 7)


def next_issue_no(target_saturday: dt.date | None = None) -> int:
    """计算目标周六对应的期号：若该期已发布则返回其期号，否则在最新期号上 +1（无历史时回退为 1）。"""
    if target_saturday is not None:
        existing = DATA_DIR / "issues" / f"{target_saturday.isoformat()}.json"
        if existing.exists():
            try:
                doc = json.loads(existing.read_text("utf-8"))
                if isinstance(doc, dict) and isinstance(doc.get("no"), int):
                    return doc["no"]
            except Exception:
                pass
    meta = latest_issue_meta()
    if isinstance(meta, dict) and isinstance(meta.get("no"), int):
        return meta["no"] + 1
    return 1


def load_editorial_plan(d: dt.date) -> dict[str, Any] | None:
    """按目标周六加载当周选题会框架 data/plans/<saturday>.json；不存在或无效时返回 None。"""
    sat = issue_saturday(d)
    path = DATA_DIR / "plans" / f"{sat.isoformat()}.json"
    if not path.exists():
        return None
    try:
        doc = json.loads(path.read_text("utf-8"))
    except Exception:
        return None
    return doc if isinstance(doc, dict) else None


def format_plan_summary(plan: dict[str, Any], *, sections: list[str] | None = None) -> str:
    """将周一选题会框架格式化为紧凑中文提示块，供下游生成器注入。"""
    if not isinstance(plan, dict):
        return ""

    status = str(plan.get("status") or "draft")
    status_hint = {
        "draft": "draft（周一自动初稿：软引导，若周中出现重大突发可适度调整）",
        "confirmed": "confirmed（编辑已确认：主方向，优先遵循）",
        "locked": "locked（编辑已锁定：强约束，须严格执行锁定项）",
    }.get(status, status)

    lines: list[str] = []
    issue_no = plan.get("issueNo")
    issue_day = plan.get("issueDay") or ""
    header_no = f"第 {issue_no:02d} 期" if isinstance(issue_no, int) else "本期"
    lines.append(f"【周一选题会框架 · {header_no}（{issue_day}）】")
    lines.append(f"- 审批状态：{status_hint}")

    editorial_notes = (plan.get("editorialNotes") or "").strip()
    if editorial_notes:
        lines.append(f"- 主编备注（最高优先级覆盖指令）：{editorial_notes}")

    if issue_day == "2027-01-02":
        from .issue11_review import guidance
        lines.append(guidance())

    theme = (plan.get("theme") or "").strip()
    if theme:
        lines.append(f"- 本期总主题：{theme}")

    cover = plan.get("coverStory")
    if isinstance(cover, dict):
        wt = (cover.get("workingTitle") or "").strip()
        hyp = (cover.get("hypothesis") or "").strip()
        mod = (cover.get("module") or "").strip()
        if wt:
            lines.append(f"- 封面故事暂定标题：{wt}" + (f"（{mod}）" if mod else ""))
        if hyp:
            lines.append(f"- 封面核心假设：{hyp}")
        key_data = [str(x).strip() for x in (cover.get("keyDataToVerify") or []) if str(x).strip()]
        if key_data:
            lines.append("- 封面待核实关键数据：" + "；".join(key_data))
        fals = (cover.get("falsificationCriteria") or "").strip()
        if fals:
            lines.append(f"- 封面证伪/切换条件：{fals}")
        backup = (cover.get("backupAngle") or "").strip()
        if backup:
            lines.append(f"- 封面备选角度：{backup}")

    special = plan.get("special")
    if isinstance(special, dict):
        sel = str(special.get("selected") or "primary")
        if sel == "skip":
            lines.append("- 周三特别报道计划：本周跳过（skip）")
        else:
            cand: dict[str, Any] | None = None
            if sel == "primary" and isinstance(special.get("primary"), dict):
                cand = special["primary"]
            elif sel.startswith("backup_") and isinstance(special.get("backups"), list):
                try:
                    idx = int(sel.split("_", 1)[1]) - 1
                    if 0 <= idx < len(special["backups"]) and isinstance(special["backups"][idx], dict):
                        cand = special["backups"][idx]
                except ValueError:
                    cand = None
            if cand:
                sp_title = (cand.get("workingTitle") or "").strip()
                sp_slug = (cand.get("suggestedSlug") or "").strip()
                sp_angle = (cand.get("angle") or "").strip()
                lines.append(
                    f"- 周三特别报道（{sel}）：{sp_title}"
                    + (f"（slug: `{sp_slug}`）" if sp_slug else "")
                    + (f" — {sp_angle}" if sp_angle else "")
                )

    cols = plan.get("columns")
    if isinstance(cols, list):
        if sections is not None:
            sec_set = set(sections)
            chosen = [c for c in cols if isinstance(c, dict) and c.get("section") in sec_set]
        else:
            chosen = [c for c in cols if isinstance(c, dict)]
        if chosen:
            total_chars = sum(c.get("target_chars") for c in chosen if isinstance(c.get("target_chars"), int))
            total_charts = sum(
                len([str(x).strip() for x in (c.get("chart_ideas") or []) if str(x).strip()])
                for c in chosen
                if isinstance(c.get("chart_ideas"), list)
            )
            totals_bits = [f"共 {len(chosen)} 篇"]
            if total_chars:
                totals_bits.append(f"目标总字数约 {total_chars:,} 字")
            if total_charts:
                totals_bits.append(f"规划配图 {total_charts} 张")
            lines.append(f"- 本批/本期分栏选题安排（{' · '.join(totals_bits)}）：")
            for c in chosen:
                sec = c.get("section") or ""
                wt = c.get("workingTitle") or ""
                ang = c.get("angle") or ""
                mod = c.get("module") or ""
                flex = c.get("flexibility") or ""
                t_chars = c.get("target_chars")
                charts = [str(x).strip() for x in (c.get("chart_ideas") or []) if str(x).strip()] if isinstance(c.get("chart_ideas"), list) else []
                follow = (c.get("followUpFrom") or "").strip()
                watch = (c.get("watchDuringWeek") or "").strip()
                notes = (c.get("notes") or "").strip()
                meta_bits = [x for x in (mod, f"弹性:{flex}" if flex else "", f"目标约{t_chars}字" if isinstance(t_chars, int) else "") if x]
                parts = [f"  * [{sec}] 《{wt}》" + (f"（{'｜'.join(meta_bits)}）" if meta_bits else "")]
                if ang:
                    parts.append(f"切入点：{ang}")
                if charts:
                    parts.append(f"配图规划({len(charts)}张)：" + " / ".join(charts))
                if follow:
                    parts.append(f"承接：{follow}")
                if watch:
                    parts.append(f"周中跟踪：{watch}")
                if notes:
                    parts.append(f"备注：{notes}")
                lines.append("；".join(parts))

    return "\n".join(lines)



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
    if path.name == "2027-01-02.charts.json":
        from .issue11_review import check_copy
        check_copy(obj)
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
