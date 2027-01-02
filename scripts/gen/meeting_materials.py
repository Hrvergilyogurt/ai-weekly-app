"""Read editorial inputs locally. A brief is evidence, never a scheduling instruction."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import os
import re
import unicodedata
from xml.etree import ElementTree as XML
from zipfile import ZipFile

from .common import ROOT


def _word(path: Path, *, with_table_flag: bool = False) -> tuple[list, dict]:
    rel = path.name
    raw = path.read_bytes()
    with ZipFile(BytesIO(raw)) as z:
        body = XML.fromstring(z.read("word/document.xml")).find("{*}body")
    if body is None:
        raise ValueError(f"Word 正文缺失 {rel}")
    # Read paragraphs in document order, including every cell. Runs may split words.
    items: list[tuple[str, bool]] = []
    for child in body:
        if child.tag.rsplit("}", 1)[-1] == "p":
            s = "".join(t.text or "" for t in child.iterfind(".//{*}t")).strip()
            if s:
                items.append((s, False))
        else:
            for p in child.iterfind(".//{*}p"):
                s = "".join(t.text or "" for t in p.iterfind(".//{*}t")).strip()
                if s:
                    items.append((s, True))
    tables = len(body.findall(".//{*}tbl"))
    if not items or not tables:
        raise ValueError(f"正文或表格缺失 {rel}")
    summary = {
        "path": rel, "sha256": sha256(raw).hexdigest(),
        "paragraphs": len(body.findall("{*}p")), "tables": tables,
    }
    if with_table_flag:
        return items, summary
    return [s for s, _ in items], summary


def _course(root: Path, index: str) -> tuple[dict, list[str]]:
    match = re.search(r"^> 来源：`(reference/course_outline/[^/`]+\.docx)`", index, re.M)
    if not match:
        raise ValueError("课程索引缺少 Word 来源")
    rel = match[1]
    def stamp(name):
        date = re.search(r"(?<!\d)(20\d{6})(?!\d)", name)
        return date[1] if date else ""
    if any(stamp(p.name) > stamp(rel) for p in (root / rel).parent.glob("*.docx")
           if not p.name.startswith("~$")):
        raise ValueError("课程索引未指向最新日期的提纲，请先同步索引")
    items, summary = _word(root / rel, with_table_flag=True)
    paras = [s for s, _ in items]
    summary["path"] = rel
    headings = {s.split()[0] for s in paras}
    required = {prefix + n for prefix, nums in (("模块", "一二三四五六七八"), ("附录", "一二三四五六七"))
                for n in nums}
    if required - headings:
        raise ValueError(f"课件缺章 {sorted(required - headings)}")
    cases = []
    section = ""
    for s, in_table in items:
        if not in_table:
            number = re.match(r"^([1-8]\.\d+)\s", s)
            if number:
                section = number[1]
        if re.match(r"^(教学案例|融资辨析|估值练习)\s", s) and len(s) <= 70:
            cases.append(f"{section} {s}")
    for s in paras:
        if re.match(r"^\d+\.\d+\.\d+\s|^管理练习\s", s) and len(s) <= 70 and not s[-1].isdigit():
            cases.append(s)
    cases = list(dict.fromkeys(cases))
    summary["caseCount"] = len(cases)
    return summary, cases


def _brief(root: Path, rel: str, title: str, aliases: tuple[str, ...]) -> dict:
    raw = (root / rel).read_bytes()
    text = raw.decode("utf-8")
    figures = re.findall(r"图[一二三四五]", text)
    sources = re.findall(r"(?m)^- \[\d+\].*https://", text)
    if f"工作题《{title}》" not in text or not figures or not sources:
        raise ValueError(f"策划摘要的工作题、图表或来源不完整 {rel}")

    # Optional local originals must never enter a prompt, JSON receipt, or GitHub logs.
    local = os.getenv("AIW_PRIVATE_BRIEF_DIR")
    if local:
        original = Path(local) / Path(rel).with_suffix(".docx").name
        paras, _ = _word(original)
        if not any(_norm(name) in _norm(paras[0]) for name in (title, *aliases)):
            raise ValueError(f"本地策划书文题不符 {rel}")
        for label in set(figures):
            if not any(s.startswith(label) for s in paras):
                raise ValueError(f"本地策划书图表不符 {rel}")
        print("[plan] 本地策划书 Word 标题、表格和图表交叉核对通过")
    return {"path": rel, "sha256": sha256(raw).hexdigest(), "sourceCount": len(sources),
            "figures": sorted(set(figures))}


def _norm(text: str) -> str:
    return re.sub(r"[\W_]", "", unicodedata.normalize("NFKC", text).casefold())


@dataclass(frozen=True)
class Hold:
    number: int
    title: str
    slug: str
    aliases: tuple[str, ...]

    def matches(self, text: str) -> bool:
        s = _norm(text)
        if any(_norm(t) in s for t in (self.title, self.slug, *self.aliases)):
            return True
        if self.slug != "optical-order-cash":
            return False
        # Require both subject and financing angle. Ordinary optics / capex coverage stays open.
        optics = "光模块" in s or ("中际旭创" in s and "新易盛" in s)
        return optics and bool(re.search(r"备货|备料|扩产|囤货|垫资|采购付现|存货|库存", s)) and bool(
            re.search(r"现金|资金|回款|收现|垫资|谁买单|谁埋单|预付|谁出钱|谁承担|占款", s))


@dataclass
class Materials:
    summary: dict
    context: str
    holds: list[Hold]

    @property
    def restriction(self) -> str:
        if not self.holds:
            return ""
        return "\n【禁止自动排期】以下仅供去重，旧拟刊日期无效。不得改题复用、列为备选、预告或写入约稿意见。其他独立议题及固定栏目照常。\n" + "\n".join(
            f"#{h.number} 《{h.title}》 / {h.slug}" for h in self.holds)

    def errors(self, doc: dict) -> list[str]:
        if doc.get("day") == "2027-01-02" and "articles" in doc:
            # Called on the proofread issue before PDF rendering and blob storage.
            from .issue11_review import check_copy
            check_copy(doc)
        # Keep items separate. Do not match citations, reading receipts or unrelated articles together.
        def items(value):
            if isinstance(value, list):
                for item in value:
                    yield from items(item)
            elif isinstance(value, dict):
                keys = ("workingTitle", "title", "angle", "deck", "hypothesis", "suggestedSlug", "slug",
                        "focus", "topic", "chart_ideas", "concept")
                yield " ".join(str(value[k]) for k in keys if value.get(k))
            elif isinstance(value, str):
                yield value

        special = doc.get("special") or {}
        weekly = doc.get("weeklyGuidance") or {}
        fields = {key: doc.get(key) for key in (
            "theme", "coverStory", "columns", "articles", "nextPreviewIdeas", "editorialNotes", "readingClass")}
        if isinstance(special, dict):
            fields.update(primary=special.get("primary"), backups=special.get("backups"))
        if isinstance(weekly, dict):
            fields["focusThemes"] = weekly.get("focusThemes")
        return [f"{key} 命中仅供研究的储备题 #{h.number}，请另选独立题材"
                for key, value in fields.items() for h in self.holds
                if any(h.matches(t) for t in items(value))]


def _meeting_copy(root: Path, brief: dict, full: str) -> str:
    """Read a public, review-only candidate and its charts without sending binary data."""
    word = Path(brief["path"]).with_suffix(".docx")
    paras, meta = _word(root / word)
    if any(line not in full for line in paras):
        raise ValueError(f"完整策划书缺少 Word 正文 {word}")
    links = re.findall(r"!\[[^\]]*\]\(\.\./\.\./(reference/editorial_briefs/figures/[\w-]+\.svg)\)", full)
    if not links or len(set(links)) != len(links) or len(links) != len(brief["figures"]):
        raise ValueError(f"完整策划书配图不全 {word}")
    charts, captions = [], []
    for rel in links:
        raw = (root / rel).read_bytes()
        svg = XML.fromstring(raw)
        labels = ["".join(node.itertext()).strip() for node in svg.findall(".//{*}text")]
        if not labels or not svg.tag.endswith("}svg"):
            raise ValueError(f"图表无可读文字 {rel}")
        charts.append({"path": rel, "sha256": sha256(raw).hexdigest()})
        captions.append(f"{rel}　" + " / ".join(labels))
    brief.update(wordPath=word.as_posix(), wordSha256=meta["sha256"], charts=charts)
    return full + "\n【配图文字】\n" + "\n".join(captions)


def load_materials(issue_no: int, index: str, root: Path = ROOT) -> Materials:
    course, cases = _course(root, index)
    pool = (root / "data/plans/TOPIC_POOL.md").read_bytes()
    entries = re.split(r"(?m)^##\s+(\d+)\.\s+", pool.decode("utf-8"))[1:]
    seen, briefs, holds, current = set(), [], [], []
    references = []
    for number, entry in zip(entries[::2], entries[1::2]):
        heading = re.match(r"《(.+?)》", entry)
        status = re.search(r"(?m)^- \*\*当前状态\*\*：`([a-z0-9_]+)`", entry)
        if not heading or not status or int(number) in seen:
            raise ValueError(f"选题池 #{number} 标题、状态或编号无效")
        seen.add(int(number))
        title, state = heading[1], status[1]
        # Optional material index. Only TOPIC_POOL supplies the title and scheduling state.
        card = root / "data/plans" / f"candidate-{number}.md"
        if card.is_file():
            details = card.read_text("utf-8")
            if f"工作题《{title}》" not in details:
                raise ValueError(f"候选材料与选题池标题不一致 #{number}")
            entry += "\n" + details
        eligible_from = re.fullmatch(r"candidate_from_issue_([1-9]\d*)", state)
        if state.startswith("candidate_from_issue_") and not eligible_from:
            raise ValueError(f"储备题 #{number} 起始期号无效")
        link = re.search(r"\(\.\./\.\./(reference/editorial_briefs/[\w-]+\.md)\)", entry)
        if (state == "manual_hold" or eligible_from or "**策划书**" in entry) and not link:
            raise ValueError(f"储备题 #{number} 缺少策划书")
        if link:
            aliases = re.search(r"(?m)^- \*\*去重别名\*\*：(.+)$", entry)
            names = tuple(t.strip() for t in aliases[1].split("｜") if t.strip()) if aliases else ()
            brief = _brief(root, link[1], title, names)
            briefs.append(dict(brief, number=int(number), status=state))
            review_only = (state == f"candidate_for_issue_{issue_no}"
                           and "- **全文参会**：" in entry)
            if state == "research_reference" or eligible_from or review_only:
                plan = "data/plans/research-" + Path(link[1]).name
                raw = (root / plan).read_bytes()
                full = raw.decode("utf-8")
                excerpt = re.search(r"(?ms)^## 选题会提要\s+(.+?)(?=^## |\Z)", full)
                if (f"工作题《{title}》" not in full or not excerpt
                        or not 0 < len(excerpt[1].strip()) <= 500
                        or excerpt[1].strip() not in (root / link[1]).read_text("utf-8")
                        or Path(plan).name not in entry):
                    raise ValueError(f"完整策划书与摘要不一致 #{number}")
                briefs[-1].update(planPath=plan, planSha256=sha256(raw).hexdigest())
                if review_only:
                    holds.append(Hold(int(number), title, Path(link[1]).stem, names))
                    current.append(f"#{number} {state} 《{title}》（仅供研读，禁止自动排期）")
                    references.append(_meeting_copy(root, briefs[-1], full))
                    continue
                if eligible_from:
                    # Validate the files for all issues, but only include the pitch from its first eligible meeting.
                    if issue_no >= int(eligible_from[1]):
                        current.append(f"#{number} candidate（未排期，仅供比较）《{title}》 " + excerpt[1].strip())
                    continue
                holds.append(Hold(int(number), title, Path(link[1]).stem, names))
                print(f"[plan] 研究储备 #{number} {plan} 核对通过，课件 SHA256={course['sha256']}")
                references.append(f"《{title}》 " + excerpt[1].strip())
            if state == "manual_hold":
                holds.append(Hold(int(number), title, Path(link[1]).stem, names))
        if state in {f"{s}_for_issue_{issue_no}" for s in ("candidate", "queued", "locked")}:
            current.append(f"#{number} {state} 《{title}》")
    if not seen:
        raise ValueError("选题池为空")
    files = {p.relative_to(root).as_posix() for p in (root / "reference/editorial_briefs").glob("*.md")}
    if files != {b["path"] for b in briefs}:
        raise ValueError("策划书未与选题池关联，请检查路径和状态")
    summary = {"course": course, "poolCount": len(seen), "poolSha256": sha256(pool).hexdigest(),
               "briefs": briefs, "held": [h.number for h in holds]}
    context = "【本期选题池记录】locked 已确定，queued 已排队，candidate 仅供比较。不得自动提升优先级。\n"
    context += "\n".join(current) or "无指定条目"
    context += "\n【课件正文案例索引，仅供定位章节】\n" + "\n".join(cases)
    if references:
        context += "\n【未排期研究材料，仅供背景核对】\n" + "\n".join(references)
    materials = Materials(summary, context, holds)
    print(f"[plan] 课件 {Path(course['path']).name} {course['paragraphs']} 段 {course['tables']} 表，"
          f"选题池 {len(seen)} 条，公开策划摘要 {len(briefs)} 份，暂停 {summary['held']}")
    return materials
