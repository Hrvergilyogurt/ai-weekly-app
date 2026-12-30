"""Source gate for newly generated specials. Never publish search prose as evidence."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
from urllib.parse import urldefrag, urlsplit

from . import meeting_audit as audit
from .common import normalize_url_https
from .gemini import ResearchResult, SourceLink

MIN_SOURCES = 6


def receipt(**fields):
    path = os.environ.get("AIW_SPECIAL_AUDIT")
    if path:
        with Path(path).open("a", encoding="utf-8") as out:
            print(json.dumps(fields, ensure_ascii=False), file=out)


def retrieve(search, prompt, system, planned=()):
    """Only use actual grounding links and individually fetched editorial leads."""
    pool, notes, seen = {}, [], set()
    leads = [SourceLink(s.get("label") or "", s["url"]) for s in planned
             if isinstance(s, dict) and isinstance(s.get("url"), str)]
    for turn in range(1, 4):
        hint = "" if turn == 1 else (
            "\n上次可用原文不足。沿用同一事件，换用中英文关键词逐项搜索政府、企业或研究机构原件。"
            "必须调用 Google Search 并返回独立来源。已有可读链接：" + str(list(pool)) +
            ("\n首次调研线索（仅供检索）：" + notes[0][:600] if notes else ""))
        result = search(prompt + hint, system=system, pro=True, resolve_redirects=False)
        if result.text:
            notes.append(result.text)
        todo = {}
        for origin, links in (("search", result.sources[:24]), ("plan", leads[:16] if turn == 1 else [])):
            for link in links:
                url = urldefrag(normalize_url_https(link.url)).url
                if url not in seen and url.startswith("https://"):
                    todo.setdefault(url, (origin, link.title))
                elif origin == "search" and url in pool:
                    pool[url]["origin"] = "search"
        seen.update(todo)
        with ThreadPoolExecutor(max_workers=6) as workers:
            for url, row in zip(todo, workers.map(audit.get_text, todo)):
                origin, title = todo[url]
                final = urldefrag(row.get("final", "")).url
                host = urlsplit(final).hostname or ""
                good = (row.get("text") and row["chars"] <= 100000 and host
                        and not host.endswith("vertexaisearch.cloud.google.com")
                        and row["sha256"] not in {r["sha256"] for r in pool.values()})
                if good:
                    pool[final] = dict(row, origin=origin, title=title, url=final)
                elif final in pool and origin == "search":
                    pool[final]["origin"] = origin
                receipt(stage="fetch", turn=turn, origin=origin, candidate=sha256(url.encode()).hexdigest(),
                        url=final if good else "", chars=row.get("chars", 0), digest=row.get("sha256"),
                        outcome="readable" if good else row.get("reason", "重复、超长或未解析"))
        grounded = sum(r["origin"] == "search" for r in pool.values())
        print(f"[special] 搜索 {turn}：返回 {len(result.sources)}，累计可读搜索原文 {grounded}，总可读 {len(pool)}")
        receipt(stage="search", turn=turn, returned=len(result.sources), grounded=grounded, usable=len(pool))
        if grounded and len(pool) >= max(MIN_SOURCES, 8):
            break
    if not grounded or len(pool) < MIN_SOURCES:
        raise RuntimeError("特别报道缺少可读搜索原文或独立原文少于六份，停止生成")
    links = [SourceLink(row["title"], url) for url, row in pool.items()]
    return ResearchResult("\n".join(notes), links), pool


def verify(doc, pool):
    urls = [s["url"] for s in doc["sources"]]
    errors = []
    if not MIN_SOURCES <= len(urls) <= 20 or len(set(urls)) != len(urls):
        errors.append("须引用 6–20 份不同的可读原文")
    for i, url in enumerate(urls):
        if url not in pool:
            errors.append(f"来源 {i+1} 不在核验清单，请删除或改用清单内的原件")
    if not any(pool.get(u, {}).get("origin") == "search" for u in urls):
        errors.append("缺少来自本次真实检索的可读原文")
    if errors:
        receipt(stage="blocked", errors=errors)
        return errors
    # The meeting desk's judge checks exact substrings in both draft and full text.
    statements = audit.claims({"special": {k: doc.get(k) for k in ("title", "deck", "body")}})
    rows = [dict(pool[u], id=i + 1) for i, u in enumerate(urls)]
    batches = []
    for row in rows:
        if not batches or len(batches[-1]) >= 4 or sum(r["chars"] for r in batches[-1]) + row["chars"] > 100000:
            batches.append([])
        batches[-1].append(row)
    with ThreadPoolExecutor(max_workers=3) as workers:
        list(workers.map(lambda batch: audit.review(batch, statements), batches))
    primary = 0
    for row in rows:
        checks = row.get("checks", [])
        ok = row["status"] == "支持" and checks and all(
            c.get("quote") and c.get("verdict") == "支持" for c in checks)
        if not ok:
            why = next((c["reason"] for c in checks if c["verdict"] != "支持"), "")
            errors.append(f"来源 {row['id']} {row['status']}，请修订主张或换用其他原文。{why}")
        elif row.get("kind") == "一手":
            primary += 1
        receipt(stage="review", url=row["url"], digest=row["sha256"], origin=row["origin"],
                kind=row.get("kind"), status=row["status"], checks=[
                    {k: c.get(k) for k in ("field", "offset", "verdict")} for c in checks])
    if not primary:
        errors.append("缺少能直接支持文中主张的一手原文")
    print(f"[special] 逐页比对 {len(rows)} 份原文，其中一手支持 {primary}，问题 {len(errors)}")
    receipt(stage="decision", passed=not errors, reviewed=len(rows), primary=primary)
    return errors
