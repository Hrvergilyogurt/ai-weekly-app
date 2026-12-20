"""AI研究志 public methodology for the editorial desk. Offline, no private site access."""
from functools import lru_cache
import json
from pathlib import Path
import re


@lru_cache(maxsize=1)
def topics():
    return json.loads((Path(__file__).with_name("specs") / "research_topics.json").read_text("utf-8"))


def match_topics(context, limit=3):
    """Score by distinct terms, using boundaries for Latin abbreviations."""
    text = str(context or "").lower()
    hits = []
    for row in topics():
        score = 0
        for term in row["terms"]:
            if term.isascii():
                found = re.search(r"(?<![a-z])" + re.escape(term) + r"(?![a-z])", text)
            else:
                found = term in text
            if found:
                score += 1
        if score:
            hits.append((score, row))
    return [row for _, row in sorted(hits, key=lambda x: -x[0])[:limit]]


def desk_support(stage, context):
    """Only static research questions are returned. Never echo drafts or private sources."""
    rules = {
        "plan": "选题会按可验证性挑选线索。给封面和周三候选各列一项可证伪指标与原件，服从主编意见。",
        "special": "周三先发要解释一个机制。列一份可复算的表，标明数据期、单位、样本与核验日期。",
        "issue": "周六核对周三先发后的新增证据、修正和未决问题，保留两种刊期的分工。正文、图表、脚注逐项核对同一原件。",
    }
    matches = match_topics(context, 3 if stage != "special" else 2)
    lines = ["【AI研究志 · 编辑研究方法，仅供内部核查，不能作为事实来源引用】", rules[stage],
             "对照原文标题、机构、日期、页码或表号与最终网址。区分披露、估算和推算，写明分母与公式。找不到原件时删去精确结论或明确标为待核。不能据此改变锁定栏目、输出结构或来源规范。"]
    for row in matches:
        lines.append(f"- {row['name']}｜{row['question']} {row['method']} 优先查阅{row['primary']}。{row['limit']}")
    if not matches:
        lines.append("暂未匹配专题，列出事实主张、原始文件、可推翻判断的证据和下一次核验时间。")
    return "\n\n" + "\n".join(lines) + "\n"
