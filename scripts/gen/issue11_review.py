"""Issue 11 only. A review window never proves an outcome."""
from __future__ import annotations
import datetime as dt
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

DAY = "2027-01-02"
PLANS = Path(__file__).resolve().parents[2] / "data" / "plans"
WINDOWS = {"platform": "2027-01-01T06:00:00+08:00", "s6088": "2027-01-02T13:00:00+08:00"}
HOSTS = {
    "platform": ("uscourts.gov", "stretto.com", "character.ai", "doj.state.or.us", "justice.gov"),
    "s6088": ("congress.gov", "govinfo.gov", "whitehouse.gov", "archives.gov", "senate.gov", "house.gov"),
}
LABEL = {"platform": "Character.AI 消费平台", "s6088": "S. 6088"}


def read_checks(plans=PLANS):
    obj = json.loads((plans / "rechecks" / (DAY + ".json")).read_text("utf-8"))
    if obj.get("issueDay") != DAY or set(obj["checks"]) != set(WINDOWS):
        raise ValueError("第11期复核记录不完整")
    return obj["checks"]


_WARNED_KEYS: set[str] = set()


def _warn_overdue(key):
    if key in _WARNED_KEYS:
        return
    _WARNED_KEYS.add(key)
    print(f"::warning::{LABEL[key]} 已到复核时间，尚无有效结论，仅用保守表述")


def review(checks, now=None):
    """Validate source metadata, not the merits of a document. Never auto-promote."""
    now = now or dt.datetime.now(dt.timezone.utc)
    lines = ["【第11期复核，优先于旧材料，内部状态不得抄入正文】"]
    for key, start in WINDOWS.items():
        item = checks[key]
        state = item["status"]
        window = dt.datetime.fromisoformat(start)
        if (item["reviewAfter"] != start or not item["wording"].strip()
                or state not in {"pending", "unresolved", "verified"}):
            raise ValueError(f"{key} 复核时间、状态或措辞无效")
        checked = item.get("checkedAt")
        stamp = dt.datetime.fromisoformat(checked) if checked else None
        if (state == "pending") != (stamp is None) or (stamp and (not stamp.tzinfo or stamp > now)):
            raise ValueError(f"{key} 复核时间戳无效")
        sources = []
        if state == "verified":
            old = {urlsplit(url)[:3] for url in item["lookup"]}
            for ref in item["evidence"]:
                url = urlsplit(ref["url"])
                h = url.hostname or ""
                if (url.scheme != "https" or not any(h == d or h.endswith("." + d) for d in HOSTS[key])
                        or url[:3] in old or not url.path.strip("/") or not ref["locator"].strip()
                        or re.search(r"119s6088enr|Sale_Order_with_Exhibits_A-C_12-22-26", url.path, re.I)):
                    raise ValueError(f"{key} 需要新的正式文件及定位")
                sources.append(ref["url"] + " " + ref["locator"])
            if not sources or not item.get("note", "").strip():
                raise ValueError(f"{key} 缺少复核证据与结论说明")
        elif state == "unresolved" and not item.get("note", "").strip():
            raise ValueError(f"{key} 须写明未决原因")
        if state != "verified":
            if now >= window and (stamp is None or stamp < window):
                _warn_overdue(key)
            lines.append(f"{LABEL[key]} 仅可采用已证阶段。{item['wording']} 不推定后续结果。")
        else:
            lines.append(f"{LABEL[key]} 结果只可逐句引用以下已核表述。{item['wording']} " + " / ".join(sources))
    return "\n".join(lines)


def guidance(plans=PLANS):
    # The meeting digest is truncated. Pass actual copy and sources to downstream writers.
    passages = (plans / (DAY + ".copy.md")).read_text("utf-8")
    briefs = (plans / (DAY + ".briefs.md")).read_text("utf-8")
    return "\n\n".join([review(read_checks(plans)), "各稿可用事实及出处，保留时间和归因", briefs, passages])


def paragraphs(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for v in value:
            yield from paragraphs(v)
    elif isinstance(value, dict):
        for k, v in value.items():
            if k not in {"sources", "url", "lookup", "generated", "inputsSummary"}:
                yield from paragraphs(v)


_STRIP_RE = re.compile(r"[\s*\x60\u200b\u200c\u200d\ufeff]")
_PLAT_SUBJECT_RE = re.compile(
    r"Character\.?AI|消费平台|平台交易|平台资产|平台出售|2,?470万美元|SmirksandPangs",
    re.I,
)
_PLAT_UNCLOSED_RE = re.compile(
    r"未交割|未完成交割|待交割|尚未.{0,12}(?:完成)?交割|未(?:能)?.{0,12}完成交割",
    re.I,
)
_PLAT_TERM_VERB_RE = re.compile(
    r"终止|取消|流产|作废|失败|撤回|延期|推迟|延后|中止",
    re.I,
)
_PLAT_VERB_NEG_RE = re.compile(
    r"(?:并未|没有|不再|并非|未曾|无|非|未|不)$"
)
_PLAT_CONTRADICT_RE = re.compile(
    r"(?:终止|取消|流产|作废|失败|撤回|延期|推迟|延后|中止|未|尚未|未完成|待).{0,12}(?:交割|完成交割)"
    r"|自动终止",
    re.I,
)
_PLAT_DISNEY_ACQ_RE = re.compile(
    r"(?:迪士尼|Disney)[^；;。！？]{0,40}?"
    r"(收购|买下|接手|拿下|受让|购得|买断|bought|acquired|purchased|closeditsacquisitionof)"
    r"[^；;。！？]{0,18}(?:Character\.?AI|消费平台|平台资产|平台)",
    re.I,
)
_PLAT_SOLD_TO_DISNEY_RE = re.compile(
    r"(?:Character\.?AI|消费平台|平台资产|平台出售|platform)[^；;。！？]{0,48}?"
    r"(售予|出售给|卖给|移交给|交割给|转让给|由.{0,6}承接|归.{0,6}所有|soldto|acquiredby|boughtby|purchasedby)"
    r"[^，,；;。！？]{0,12}(迪士尼|Disney)",
    re.I,
)
_PLAT_BUYER_IS_DISNEY_RE = re.compile(
    r"(?:买方|买家|收购方|受让方|buyer)[^，,；;。！？]{0,6}?(?:为|是|系|[:：]|is|不含|不包括)"
    r"([^，,；;。！？]{0,24}?)(?:迪士尼|Disney)",
    re.I,
)
_PLAT_DISNEY_IS_BUYER_RE = re.compile(
    r"(?:迪士尼|Disney)([^，,；;。！？]{0,12}?)(?:是|为|成为)[^，,；;。！？]{0,20}(?:平台)?(?:买方|买家|收购方|受让方)",
    re.I,
)
_PLAT_DISNEY_IS_BUYER_EN_RE = re.compile(
    r"Disney([^，,；;。！？]{0,12}?)(?:is|was|becomes?)(not|never|no)?(?:the|a)?(?:Character\.?AI|platform)?(?:buyer|acquirer|purchaser)",
    re.I,
)
_PLAT_BUYER_NEG_RE = re.compile(r"并非|不是|非|并未|未曾|没有|无|不(?:含|包括|是|为|会)")
_PLAT_ALL_DATA_RE = re.compile(
    r"(?:所有|全部)(?:美国|历史|成年|未成年人?|个人|敏感|用户|账户|平台|聊天|对话|与|及|、){0,6}"
    r"(?:数据|记录|信息|内容|资料|语料)",
    re.I,
)
_PLAT_ALL_DATA_NEG_RE = re.compile(
    r"(?:并非|不是|不等于|不代表|不包括|并不|不含|绝非|严禁|禁止|不得|不涉及)"
    r"(?:将|把|转移|转让|出售|变现|涵盖|涉及|移交)?$"
)
_PLAT_ALL_DATA_DBL_NEG_RE = re.compile(r"都不(?:会|能|得)?(?:移交|转让|转移|出售|删除)|吗$")
_DATE_RE = re.compile(
    r"(?:(20\d{2})[年./-])?(?<!\d)(\d{1,2})(?:月(\d{1,2})日?|[./-](\d{1,2})(?![\d亿万元美%％]))"
)
_EN_MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6,
    "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}
_EN_DATE_RE = re.compile(
    r"(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|"
    r"Aug(?:ust)?|Sep(?:t|tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
    r"\.?(\d{1,2})(?:,?(20\d{2}))?",
    re.I,
)


def _normalize_text(text: str) -> str:
    return _STRIP_RE.sub("", text)


def _extract_dates(text: str) -> list[tuple[str | None, int, int]]:
    dates = []
    for m in _DATE_RE.finditer(text):
        year, month = m.group(1), int(m.group(2))
        day = int(m.group(3) or m.group(4))
        if 1 <= month <= 12 and 1 <= day <= 31:
            dates.append((year, month, day))
    for m in _EN_DATE_RE.finditer(text):
        month = _EN_MONTHS.get(m.group(1).lower())
        day = int(m.group(2))
        year = m.group(3)
        if month and 1 <= day <= 31:
            dates.append((year, month, day))
    return dates


def _is_dec31(date_tuple: tuple[str | None, int, int]) -> bool:
    year, month, day = date_tuple
    return year in (None, "2026") and month == 12 and day == 31


def _has_unnegated_term(clause: str, allow_unclosed: bool = False) -> bool:
    if not allow_unclosed and _PLAT_UNCLOSED_RE.search(clause):
        return True
    for m in _PLAT_TERM_VERB_RE.finditer(clause):
        prefix = clause[max(0, m.start() - 6):m.start()]
        if not _PLAT_VERB_NEG_RE.search(prefix):
            return True
    return False


def _has_disney_buyer_claim(clause: str) -> bool:
    for m in _PLAT_DISNEY_ACQ_RE.finditer(clause):
        verb_prefix = clause[max(0, m.start(1) - 10):m.start(1)]
        if not re.search(
            r"(?:并未|未曾|没有|不是|并非|不会|未能|否认|拒绝|放弃|无意|未|不|didnot|wasnot|werenot|not|never|hasnot|havenot|willnot)$",
            verb_prefix,
            re.I,
        ):
            return True
    for m in _PLAT_SOLD_TO_DISNEY_RE.finditer(clause):
        verb_prefix = clause[max(0, m.start(1) - 8):m.start(1)]
        buyer_prefix = clause[max(0, m.start(2) - 4):m.start(2)]
        if re.search(r"(?:并未|未曾|没有|不是|并非|未|不|didnot|wasnot|werenot|not|never)$", verb_prefix, re.I):
            continue
        if re.search(r"(?:非|不是|并非)$", buyer_prefix):
            continue
        return True
    for m in _PLAT_BUYER_IS_DISNEY_RE.finditer(clause):
        full_mid = clause[m.start():m.start(1) + len(m.group(1))]
        # Contrastive pivots ("不是 X 而是迪士尼") reaffirm Disney as buyer rather than negating it.
        neg_target = re.split(r"而是|实为|实是|却是|实际为|实际是|butrather", full_mid, flags=re.I)[-1]
        if not _PLAT_BUYER_NEG_RE.search(neg_target):
            return True
    for m in _PLAT_DISNEY_IS_BUYER_RE.finditer(clause):
        if not _PLAT_BUYER_NEG_RE.search(m.group(1)):
            return True
    for m in _PLAT_DISNEY_IS_BUYER_EN_RE.finditer(clause):
        if m.group(2):
            continue
        if re.search(r"not|never|no", m.group(1), re.I):
            continue
        return True
    return False


def _has_unnegated_all_data_claim(clause: str) -> bool:
    for m in _PLAT_ALL_DATA_RE.finditer(clause):
        prefix = clause[max(0, m.start() - 6):m.start()]
        suffix = clause[m.end():min(len(clause), m.end() + 10)]
        if _PLAT_ALL_DATA_DBL_NEG_RE.search(suffix) or (
            re.search(r"不是(?:转移|转让|出售)?$", prefix) and "吗" in clause[m.end():]
        ):
            return True
        if not _PLAT_ALL_DATA_NEG_RE.search(prefix):
            return True
    return False


def _verified_platform_clause_ok(clause: str, pattern: str) -> bool:
    """Allow concise/paraphrased closing mentions when Doc 423 is verified.

    Still blocks termination/delay/unclosed claims, Disney-as-platform-buyer
    claims, sweeping all-data transfer/monetization overclaims, and wrong dates
    (in ANY sub-clause mentioning the closing, or as non-Dec-31 dates elsewhere
    in an undated matched sub-clause).
    """
    if (
        _has_unnegated_term(clause)
        or _has_disney_buyer_claim(clause)
        or _has_unnegated_all_data_claim(clause)
    ):
        return False
    # Check EVERY comma-delimited sub-clause containing a platform-closing match
    # or a closing verb so a second sub-clause cannot smuggle a conflicting date.
    matched_sub_has_date = False
    for sub in re.split(r"[，,：:]", clause):
        if not (re.search(pattern, sub, re.I) or re.search(r"完成交割|交割完成|正式交割|已交割", sub)):
            continue
        sub_dates = _extract_dates(sub)
        if sub_dates:
            matched_sub_has_date = True
            if not all(_is_dec31(d) for d in sub_dates):
                return False
    if matched_sub_has_date:
        return True
    # No date in matched sub-clause (or subject and verb were separated by a comma):
    # allow completely undated summaries, accept Dec 31 dates across the clause,
    # and reject clauses whose only date(s) conflict with Dec 31.
    clause_dates = _extract_dates(clause)
    if not clause_dates:
        return True
    return all(_is_dec31(d) for d in clause_dates)


def check_copy(doc, checks=None):
    """Reject recurring unsupported claims, including chart captions."""
    checks = read_checks() if checks is None else checks
    review(checks)
    rules = {
        "远程门槛归属": r"(?:S\.?6088|送签稿|新法)(?:(?!EAR|现行|既有|另行|尚未|未规定|未设定|不规定|不由|由商务部).){0,30}(?:规定|设定|明确|提出|新增|将|把|远程访问|与)(?:远程)?(?:算力)?(?:门槛)?(?:定在|为)?1,?200万(?:汇总|聚合)?TPP",
        "美光履约窗口": r"(?:7|七)年(?:期)?HBM(?:照付不议)?(?:长约|合同|采购协议|供应协议|订单)|HBM(?:照付不议)?(?:长约|合同|采购协议|供应协议|订单)(?:为期|长达|期为)(?:7|七)年",
        "集采总价": r"266\.56亿(?:元)?(?:为|是|的)?(?:最终成交|合同总价|合同总金额|签约金额|成交)|(?:最终成交价|最终成交金额|合同总价|合同总金额|成交总价)(?:为|达)?266\.56亿|以266\.56亿(?:元)?成交",
        "平台销售令": r"(?:Character\.?AI|平台|2,?470万美元).{0,35}(?:待签(?:署)?(?:书面销售|书面|销售)令|等待法院签发销售令|销售令尚未签发)",
    }
    rules["法案处置未核"] = (
        r"(?:S\.?6088|该法案|该案|芯片出口管制法案)"
        r"(?:(?!尚未|未签署|未生效|未通过|并未|未能|不会|不予|不再|如果|如若|是否|拟(?:签署|否决)|一旦).){0,22}"
        r"(?:已(?:经|正式|获|经正式|于(?:20\d{2}年)?\d+月\d+日(?:被)?)?(?:总统|特朗普|白宫)?(?:签署|成法|生效|被(?:总统|特朗普|白宫)?(?:否决|签署)|遭(?:总统|特朗普|白宫)?否决|成为法律|成为公法|获总统签字|获白宫签字)|"
        r"(?:获|经)(?:总统|特朗普|白宫)(?:正式)?(?:签字|签署)|"
        r"于(?:20\d{2}年)?\d+月\d+日(?:被)?(?:总统|特朗普|白宫)?(?:签署|否决|生效|成法)|"
        r"自动生效|自然生效|无签字成法|正式成法|正式生效|遭口袋否决|获总统签署|签署成法)|"
        r"(?:总统|特朗普|白宫)(?:(?!尚未|未|并未|未能|不会|不予|不再|如果|如若|是否|拟|准备|考虑|可能|或将|预计|决定|拒绝|否认|等待).){0,12}(?:(?:已|正式|已经|于(?:20\d{2}年)?\d+月\d+日)?(?:签署|否决))了?S\.?6088"
    )
    rules["平台交割未核"] = (
        r"(?:Character\.?AI|消费平台|平台交易|平台资产|平台出售|2,?470万美元|SmirksandPangs)"
        r"(?:(?!Disney|另案|尚未|尚无|未完成|并未|未能|不再|如果不|如若|是否).){0,32}"
        r"(?:已(?:经|正式)?(?:完成)?(?:交割|移交|终止|中止)|"
        r"完成交割|自动终止|交割完成|正式交割|closedon|completed(?:the)?closing(?:on)?|closingcompleted)"
    )
    plat_approved = _normalize_text(checks["platform"]["wording"])
    plat_verified_dec31 = (
        checks["platform"]["status"] == "verified"
        and plat_approved.endswith("于2026年12月31日完成交割。")
    )
    for s in paragraphs(doc):
        for clause in re.split(r"[。！？；\n]", _normalize_text(s)):
            if _PLAT_SUBJECT_RE.search(clause):
                is_approved_exact = (
                    checks["platform"]["status"] == "verified"
                    and clause in re.split(r"[。！？；]", plat_approved)
                )
                if not is_approved_exact:
                    if (
                        _has_unnegated_term(clause, allow_unclosed=not plat_verified_dec31)
                        or _has_disney_buyer_claim(clause)
                        or _has_unnegated_all_data_claim(clause)
                    ):
                        raise ValueError(f"第11期 平台交割未核，请按核查表修订后重试。{clause[:120]}")
            for label, pattern in rules.items():
                m = re.search(pattern, clause, re.I)
                if not m:
                    continue
                if label == "平台销售令":
                    prefix = clause[max(0, m.start() - 6):m.end()]
                    if re.search(r"(?:并非|不是|无需|不再)(?:仍)?(?:待签|等待)", prefix):
                        continue
                if label == "美光履约窗口" and re.search(
                    r"(?:未披露|无法证明|未证实|不代表|未确认|不等于).{0,16}(?:HBM|特定HBM)(?:合同|长约|协议).{0,8}(?:为期|长达|期限|7年|七年)"
                    r"|(?:未披露|无法证明|未证实|不代表|未确认|不等于)为?(?:7|七)年(?:期)?HBM",
                    clause,
                    re.I,
                ):
                    continue
                key = {"平台交割未核": "platform", "法案处置未核": "s6088"}.get(label)
                if key and checks[key]["status"] == "verified":
                    # A verified extension or veto must not authorize the opposite outcome.
                    approved = _normalize_text(checks[key]["wording"])
                    if clause in re.split(r"[。！？；]", approved):
                        continue
                    # Markdown and rendered subheads must match the approved closing, not just the buyer.
                    if key == "platform" and approved.endswith("于2026年12月31日完成交割。"):
                        heading = re.sub(r"\s+", "", checks[key].get("approvedHeading", "")).rstrip("？")
                        if heading and re.sub(r"^#{1,6}", "", clause) == heading:
                            continue
                        if _verified_platform_clause_ok(clause, pattern):
                            continue
                raise ValueError(f"第11期 {label}，请按核查表修订后重试。{clause[:120]}")
