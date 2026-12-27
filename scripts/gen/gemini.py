"""Gemini API 客户端（纯标准库，支持 AQ. / AIza 密钥、Google Search Grounding 与结构化 JSON 输出）。

环境变量：
- GEMINI_API_KEY       必填，Google AI Studio API Key（AQ. 或 AIza 开头）
- GEMINI_MODEL         可选，日常任务模型，默认 gemini-3.8-flash
- GEMINI_PRO_MODEL     可选，长文/周刊模型，默认与 GEMINI_MODEL 相同（可设为 gemini-3.1-pro-preview 等）
- GEMINI_BASE_URL      可选，默认 https://generativelanguage.googleapis.com/v1beta
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any


DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_MODEL = "gemini-3.8-flash"


@dataclass
class SourceLink:
    title: str
    url: str


@dataclass
class ResearchResult:
    text: str
    sources: list[SourceLink] = field(default_factory=list)
    queries: list[str] = field(default_factory=list)


def get_api_key() -> str:
    key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not key:
        raise RuntimeError("缺少环境变量 GEMINI_API_KEY")
    return key


def get_base_url() -> str:
    return (os.environ.get("GEMINI_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")


def get_model(pro: bool = False) -> str:
    base = (os.environ.get("GEMINI_MODEL") or DEFAULT_MODEL).strip()
    if pro:
        return (os.environ.get("GEMINI_PRO_MODEL") or base).strip()
    return base


def _resolve_redirect(url: str, timeout: int = 4) -> str:
    """将 Gemini grounding 的 vertexaisearch 跳转链接解析为真实目标 URL；失败时保留原链接。"""
    if "vertexaisearch.cloud.google.com/grounding-api-redirect" not in url:
        return url
    req = urllib.request.Request(
        url,
        method="HEAD",
        headers={"User-Agent": "Mozilla/5.0 (compatible; AIWeeklyBot/1.0)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            final_url = resp.geturl()
            if final_url and final_url.startswith("http"):
                return final_url
    except Exception:
        pass
    return url


def _extract_grounding(candidate: dict[str, Any], resolve_redirects: bool = True) -> tuple[list[SourceLink], list[str]]:
    gm = candidate.get("groundingMetadata") or candidate.get("grounding_metadata") or {}
    queries = list(gm.get("webSearchQueries") or gm.get("web_search_queries") or [])
    raw_items: list[tuple[str, str]] = []
    for chunk in gm.get("groundingChunks") or gm.get("grounding_chunks") or []:
        web = chunk.get("web") or {}
        uri = (web.get("uri") or "").strip()
        title = (web.get("title") or "").strip()
        if uri and uri.startswith("http"):
            raw_items.append((title, uri))

    if resolve_redirects and raw_items:
        with ThreadPoolExecutor(max_workers=8) as pool:
            resolved_urls = list(pool.map(_resolve_redirect, [u for _, u in raw_items]))
    else:
        resolved_urls = [u for _, u in raw_items]

    seen: set[str] = set()
    sources: list[SourceLink] = []
    for (title, _), uri in zip(raw_items, resolved_urls):
        if uri in seen:
            continue
        seen.add(uri)
        sources.append(SourceLink(title=title or uri, url=uri))
    return sources, queries


def _extract_text(resp: dict[str, Any]) -> str:
    candidates = resp.get("candidates") or []
    if not candidates:
        raise RuntimeError(f"Gemini 返回空 candidates: {json.dumps(resp, ensure_ascii=False)[:400]}")
    parts = (candidates[0].get("content") or {}).get("parts") or []
    texts = [p.get("text", "") for p in parts if "text" in p and not p.get("thought")]
    return "".join(texts).strip()


def _strip_json_fences(text: str) -> str:
    text = text.strip()
    m = re.match(r"^```(?:json)?\s*\n(.*)\n```\s*$", text, re.S)
    if m:
        return m.group(1).strip()
    # 兜底：截取最外层 { ... } 或 [ ... ]
    start_obj, start_arr = text.find("{"), text.find("[")
    starts = [i for i in (start_obj, start_arr) if i >= 0]
    if not starts:
        return text
    s = min(starts)
    end_ch = "}" if text[s] == "{" else "]"
    e = text.rfind(end_ch)
    return text[s : e + 1] if e > s else text


def _sanitize_schema_for_gemini(schema: Any) -> Any:
    """将 JSON Schema 清理为 Gemini responseJsonSchema 稳定支持的子集。"""
    if isinstance(schema, list):
        return [_sanitize_schema_for_gemini(x) for x in schema]
    if not isinstance(schema, dict):
        return schema
    drop = {"$schema", "$id", "title", "default", "examples", "additionalProperties"}
    out: dict[str, Any] = {}
    for k, v in schema.items():
        if k in drop:
            continue
        if k == "type" and isinstance(v, list):
            # Gemini 对 ["string", "null"] 支持有限，若含 object/string 取主类型
            non_null = [t for t in v if t != "null"]
            out[k] = non_null[0] if non_null else "string"
            if "null" in v:
                out["nullable"] = True
            continue
        out[k] = _sanitize_schema_for_gemini(v)
    return out


def call_gemini(
    payload: dict[str, Any],
    *,
    model: str | None = None,
    pro: bool = False,
    timeout: int = 180,
    retries: int = 3,
) -> dict[str, Any]:
    mdl = model or get_model(pro=pro)
    url = f"{get_base_url()}/models/{mdl}:generateContent"
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": get_api_key(),
    }

    last_err: Exception | None = None
    for attempt in range(retries):
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                err_body = e.read().decode("utf-8", errors="replace")[:800]
            except Exception:
                pass
            last_err = RuntimeError(f"Gemini HTTP {e.code} ({mdl}): {err_body}")
            if e.code in (429, 500, 502, 503, 504) and attempt + 1 < retries:
                wait = 4 * (2 ** attempt)
                print(f"[gemini] HTTP {e.code}，{wait}s 后重试 ({attempt + 1}/{retries})...", file=sys.stderr)
                time.sleep(wait)
                continue
            raise last_err
        except Exception as e:
            last_err = e
            if attempt + 1 < retries:
                wait = 4 * (2 ** attempt)
                print(f"[gemini] 网络异常 {e}，{wait}s 后重试 ({attempt + 1}/{retries})...", file=sys.stderr)
                time.sleep(wait)
                continue
            raise
    assert last_err is not None
    raise last_err


def research_with_search(
    prompt: str,
    *,
    system: str = "",
    model: str | None = None,
    pro: bool = False,
    temperature: float = 0.2,
    resolve_redirects: bool = True,
) -> ResearchResult:
    """第一步：启用 Google Search Grounding 检索事实、数字与来源链接。"""
    payload: dict[str, Any] = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "tools": [{"google_search": {}}],
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": 16384,
        },
    }
    if system:
        payload["systemInstruction"] = {"parts": [{"text": system}]}
    resp = call_gemini(payload, model=model, pro=pro)
    text = _extract_text(resp)
    cand = (resp.get("candidates") or [{}])[0]
    sources, queries = _extract_grounding(cand, resolve_redirects=resolve_redirects)
    return ResearchResult(text=text, sources=sources, queries=queries)


def _parse_json_lenient(raw: str) -> Any:
    """容错解析模型返回的 JSON（处理字符串内未转义换行/制表符与多余围栏）。"""
    candidates = [raw, _strip_json_fences(raw)]
    for text in candidates:
        for strict in (True, False):
            try:
                return json.loads(text, strict=strict)
            except json.JSONDecodeError:
                pass
        # 清理罕见的不可见 ASCII 控制字符（保留 \t \n \r）
        sanitized = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
        try:
            return json.loads(sanitized, strict=False)
        except json.JSONDecodeError:
            pass
    # 抛出最原始解析错误便于定位
    return json.loads(candidates[-1])


def generate_json(
    prompt: str,
    *,
    system: str = "",
    schema: dict[str, Any] | None = None,
    model: str | None = None,
    pro: bool = False,
    use_search: bool = False,
    temperature: float = 0.25,
    max_output_tokens: int = 32768,
    parse_retries: int = 2,
) -> Any:
    """第二步：生成严格 JSON（可选附带 responseJsonSchema 或 Google Search，含 JSON 容错与自动重试）。"""
    gen_cfg: dict[str, Any] = {
        "temperature": temperature,
        "maxOutputTokens": max_output_tokens,
        "responseMimeType": "application/json",
    }
    if schema is not None:
        gen_cfg["responseJsonSchema"] = _sanitize_schema_for_gemini(schema)

    payload: dict[str, Any] = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": gen_cfg,
    }
    if system:
        payload["systemInstruction"] = {"parts": [{"text": system}]}
    if use_search:
        payload["tools"] = [{"google_search": {}}]

    last_err: Exception | None = None
    for attempt in range(parse_retries + 1):
        resp = call_gemini(payload, model=model, pro=pro)
        raw = _extract_text(resp)
        try:
            return _parse_json_lenient(raw)
        except json.JSONDecodeError as e:
            last_err = e
            if attempt < parse_retries:
                print(f"[gemini] JSON 解析失败（{e}），重新生成 ({attempt + 1}/{parse_retries})...", file=sys.stderr)
                continue
            raise
    assert last_err is not None
    raise last_err


def generate_text(
    prompt: str,
    *,
    system: str = "",
    model: str | None = None,
    pro: bool = False,
    temperature: float = 0.4,
    max_output_tokens: int = 16384,
) -> str:
    """纯文本生成（例如封面插图 SVG）。"""
    payload: dict[str, Any] = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": max_output_tokens,
        },
    }
    if system:
        payload["systemInstruction"] = {"parts": [{"text": system}]}
    resp = call_gemini(payload, model=model, pro=pro)
    return _extract_text(resp)


def format_sources_for_prompt(sources: list[SourceLink], limit: int = 40) -> str:
    if not sources:
        return "（本次检索未返回独立 grounding 链接，请勿编造 URL）"
    lines = []
    for idx, s in enumerate(sources[:limit], 1):
        lines.append(f"{idx}. {s.title} | {s.url}")
    return "\n".join(lines)
