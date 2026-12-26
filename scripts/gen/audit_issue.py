"""Independent pre-publication fact, citation, and URL hard-audit gate (Issue 10+).

Enforces the five editorial prohibitions codified after the Issue 09 audit:
1. No guessed/fabricated URLs (e.g. non-UUID ft.com/content/*, fake internal domains, vertexaisearch).
2. No bare institutional homepages substituting for specific research reports.
3. No secondary media/aggregator domains labeled as primary 「企业披露」.
4. Strict SEC EDGAR CIK consistency against the issuer named in the source label.
5. No leaked internal slugs, duplicate titles, missing SVGs, malformed ask blocks, or banned buzzwords.

Usage:
    python3 -m scripts.gen.audit_issue [data/issues/YYYY-MM-DD.json] [--strict]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

from .common import BANNED_BUZZWORDS, ROOT

# Canonical SEC EDGAR CIK whitelist (leading zeros stripped)
KNOWN_SEC_CIKS: dict[str, str] = {
    "coreweave": "1769628",
    "crwv": "1769628",
    "oracle": "1341439",
    "甲骨文": "1341439",
    "orcl": "1341439",
    "nvidia": "1045810",
    "英伟达": "1045810",
    "nvda": "1045810",
    "spacex": "1181412",
    "space exploration technologies": "1181412",
    "micron": "723125",
    "美光": "723125",
    "sterling": "874238",
    "strl": "874238",
    "comfort systems": "1035983",
    "emcor": "105634",
    "broadcom": "1730168",
    "博通": "1730168",
    "microsoft": "789019",
    "微软": "789019",
    "alphabet": "1652044",
    "google": "1652044",
    "meta": "1326801",
    "amazon": "1018724",
    "asml": "937966",
}

BANNED_HOSTS = (
    "aiweek.cn",
    "aiweekly.cn",
    "ai-business-weekly.com",
    "aibusinessweekly.com",
    "vertexaisearch.cloud.google.com",
    "drive.google.com",
    "bit.ly",
    "t.co",
    "goo.gl",
)

NON_PRIMARY_DOMAINS = (
    "fool.com",
    "wsj.com",
    "ft.com",
    "reuters.com",
    "bloomberg.com",
    "cnbc.com",
    "techcrunch.com",
    "theinformation.com",
    "seekingalpha.com",
    "investing.com",
    "reddit.com",
    "medium.com",
    "caixin.com",
    "36kr.com",
    "cls.cn",
    "wallstreetcn.com",
    "163.com",
    "sina.com",
    "sina.cn",
    "federalreserve.gov",
    "bls.gov",
    "customs.gov.cn",
    "bis.gov",
    "agc.org",
    "kbra.com",
)

BARE_HOMEPAGE_HOSTS = (
    "bloomberg.com",
    "reuters.com",
    "wsj.com",
    "ft.com",
    "sec.gov",
    "bls.gov",
    "federalreserve.gov",
)

FT_UUID_RE = re.compile(r"^/content/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/?$", re.I)
SEC_CIK_RE = re.compile(r"/Archives/edgar/data/0*(\d+)/", re.I)
INTERNAL_SLUG_RE = re.compile(r"\b(view\s*:|gpu-debt-clearing|ai-compute-inflection|claude\.ai)\b", re.I)


def audit_issue_file(meta_path: Path) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) for a single issue metadata JSON and its contentAsset."""
    errors: list[str] = []
    warnings: list[str] = []

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    content_id = meta.get("contentAsset")
    if not content_id:
        return [f"{meta_path.name}: missing contentAsset"], warnings
    blob_path = ROOT / f"assets/blob/{content_id}.json"
    if not blob_path.exists():
        return [f"{meta_path.name}: missing contentAsset blob {blob_path}"], warnings

    data = json.loads(blob_path.read_text(encoding="utf-8"))
    articles = data.get("articles", [])

    # 1. Duplicate titles & title length
    seen_titles: set[str] = set()
    for a in articles:
        aid = a.get("id", "?")
        title = str(a.get("title", "")).strip()
        if title in seen_titles:
            errors.append(f"[DUPLICATE_TITLE] {aid}: '{title}'")
        seen_titles.add(title)
        if len(title) > 20:
            warnings.append(f"[LONG_TITLE] {aid} ({len(title)} chars): '{title}'")

        # 2. Body blocks: ask, buzzwords, internal slugs
        hs = [str(b.get("text", "")) for b in a.get("body", []) if b.get("t") == "h"]
        for idx, b in enumerate(a.get("body", [])):
            if b.get("t") == "ask" and (not str(b.get("q", "")).strip() or not str(b.get("a", "")).strip()):
                errors.append(f"[MALFORMED_ASK] {aid}.body[{idx}]: ask block must contain non-empty q and a")
            btxt = json.dumps(b, ensure_ascii=False)
            for w in BANNED_BUZZWORDS:
                if w in btxt:
                    errors.append(f"[BUZZWORD] {aid}.body[{idx}] contains '{w}'")
            if INTERNAL_SLUG_RE.search(btxt):
                errors.append(f"[INTERNAL_SLUG] {aid}.body[{idx}] leaks internal identifier")

        # 3. Figures: existence & after anchor
        for fidx, f in enumerate(a.get("figures", [])):
            after = str(f.get("after", "")).strip()
            if after and after not in hs:
                errors.append(f"[FIG_AFTER_MISMATCH] {aid}.figures[{fidx}]: after='{after}' not found in h headings")
            url = str(f.get("url", ""))
            if url.startswith("/_blob/"):
                bid = url.split("/_blob/")[1]
                if not (ROOT / f"assets/blob/{bid}.svg").exists():
                    errors.append(f"[MISSING_SVG] {aid}.figures[{fidx}]: assets/blob/{bid}.svg does not exist")

        # 4. Sources: URL hygiene, SEC CIK check, level discipline
        for sidx, s in enumerate(a.get("sources", [])):
            url = str(s.get("url", "")).strip()
            label = str(s.get("label", "")).strip()
            level = str(s.get("level", "")).strip()
            if not url.startswith("https://"):
                errors.append(f"[NON_HTTPS_URL] {aid}.sources[{sidx}]: {url}")
                continue
            parsed = urlparse(url)
            host = parsed.netloc.lower()
            path = parsed.path or "/"

            # Banned hosts / fake internal domains
            if any(host == bh or host.endswith("." + bh) for bh in BANNED_HOSTS):
                errors.append(f"[BANNED_HOST] {aid}.sources[{sidx}]: {url}")

            # Guessed FT content slug (non-UUID)
            if (host == "ft.com" or host.endswith(".ft.com")) and path.startswith("/content/"):
                if not FT_UUID_RE.match(path):
                    errors.append(f"[GUESSED_FT_URL] {aid}.sources[{sidx}]: non-UUID FT URL {url}")

            # Bare homepage check
            if path in ("", "/") and any(host == bh or host.endswith("." + bh) for bh in BARE_HOMEPAGE_HOSTS):
                errors.append(f"[BARE_HOMEPAGE] {aid}.sources[{sidx}]: homepage URL cannot substitute for report ({url})")

            # SEC CIK consistency check
            if "sec.gov" in host:
                m_cik = SEC_CIK_RE.search(path)
                if m_cik:
                    actual_cik = m_cik.group(1)
                    lbl_low = label.lower()
                    for kw, expected_cik in KNOWN_SEC_CIKS.items():
                        if kw in lbl_low and actual_cik != expected_cik:
                            errors.append(
                                f"[SEC_CIK_MISMATCH] {aid}.sources[{sidx}]: label mentions '{kw}' "
                                f"(expected CIK {expected_cik}) but URL has CIK {actual_cik}: {url}"
                            )
                            break

            # Evidence level vs domain discipline
            if level == "企业披露":
                if any(host == nd or host.endswith("." + nd) for nd in NON_PRIMARY_DOMAINS):
                    errors.append(
                        f"[MISLABELED_PRIMARY] {aid}.sources[{sidx}]: 「企业披露」cannot point to {host}: {url}"
                    )

            # FOMC minutes vs statement
            if "fomcminutes" in url.lower() and ("声明" in label or "决议" in label):
                errors.append(f"[FOMC_MINUTES_MISMATCH] {aid}.sources[{sidx}]: {label} -> {url}")

    return errors, warnings


def main() -> int:
    ap = argparse.ArgumentParser(description="Hard pre-publication audit for AI Weekly issues")
    ap.add_argument("issue_meta", nargs="?", help="Path to data/issues/YYYY-MM-DD.json (defaults to latest issue)")
    ap.add_argument("--strict", action="store_true", help="Treat warnings as errors")
    args = ap.parse_args()

    if args.issue_meta:
        meta_path = Path(args.issue_meta)
    else:
        issues = sorted((ROOT / "data/issues").glob("20*.json"))
        if not issues:
            print("[audit] No issue metadata files found.")
            return 0
        meta_path = issues[-1]

    errors, warnings = audit_issue_file(meta_path)
    print(f"[audit] {meta_path.name}: {len(errors)} error(s), {len(warnings)} warning(s)")
    for e in errors:
        print(f"  ERROR: {e}")
    for w in warnings:
        print(f"  WARN : {w}")

    if errors or (args.strict and warnings):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
