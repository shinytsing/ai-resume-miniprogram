from __future__ import annotations

import json
import re
from typing import Any

import httpx

from config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL
from resume_preserve import merge_preserved_version, parse_resume_preserve
from resume_template import structured_to_text


class DeepSeekError(Exception):
    pass


async def chat_completion(messages: list[dict[str, str]], temperature: float = 0.4) -> str:
    if not DEEPSEEK_API_KEY:
        raise DeepSeekError("未配置 DEEPSEEK_API_KEY，请在 backend/.env 中设置")

    url = f"{DEEPSEEK_BASE_URL.rstrip('/')}/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": DEEPSEEK_MODEL,
        "messages": messages,
        "temperature": temperature,
        "response_format": {"type": "json_object"},
    }

    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            async with httpx.AsyncClient(timeout=180.0) as client:
                resp = await client.post(url, headers=headers, json=payload)
                if resp.status_code != 200:
                    raise DeepSeekError(f"DeepSeek API 错误 ({resp.status_code}): {resp.text[:300]}")
                data = resp.json()
                return data["choices"][0]["message"]["content"]
        except (httpx.RemoteProtocolError, httpx.ReadTimeout, httpx.ConnectError) as exc:
            last_exc = exc
            continue
    raise DeepSeekError(f"DeepSeek 网络异常: {last_exc}")


def _parse_json(text: str) -> dict[str, Any]:
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{[\s\S]*\}", text)
        if match:
            return json.loads(match.group())
        raise DeepSeekError("DeepSeek 返回内容无法解析为 JSON")


def _validate_preserved_version(
    version: dict,
    preserved: dict[str, Any],
    idx: int,
) -> None:
    structured = version.get("structured") or {}

    summary = (structured.get("summary") or "").strip()
    original_summary = (preserved.get("original_summary") or "").strip()
    if original_summary and summary != original_summary:
        raise DeepSeekError(f"版本 {idx + 1} 个人优势被改写，应保持原文")

    # 固定模版：校验结构化经历是否从原文解析出；旧 preserve 模式仍比对 work_body
    if structured.get("template_mode"):
        experiences = structured.get("experiences") or []
        education = structured.get("education") or []
        if not experiences and not education:
            raise DeepSeekError(f"版本 {idx + 1} 未能解析出工作/教育经历")
    else:
        work_body = (structured.get("work_body") or structured.get("body_text") or "").strip()
        original_work = (preserved.get("work_body") or preserved.get("body_text") or "").strip()
        if work_body != original_work:
            raise DeepSeekError(f"版本 {idx + 1} 正文被修改，必须完整保留原简历经历")

    match_points = structured.get("match_points") or []
    if len(match_points) < 2:
        raise DeepSeekError(f"版本 {idx + 1} 匹配要点不足")

    terms = structured.get("highlight_terms") or []
    if len(terms) < 1 and len(match_points) < 3:
        raise DeepSeekError(f"版本 {idx + 1} 缺少高亮词或匹配要点")


def _validate_versions(
    versions: list[dict],
    preserved: dict[str, Any],
) -> None:
    if len(versions) < 2:
        raise DeepSeekError("返回版本数量不足")

    for idx, v in enumerate(versions):
        if v.get("match_score") is None:
            raise DeepSeekError(f"版本 {idx + 1} 缺少 match_score")
        _validate_preserved_version(v, preserved, idx)


async def analyze_jd(jd: str) -> dict[str, Any]:
    messages = [
        {
            "role": "system",
            "content": (
                "你是资深 HR。解析 JD 并输出严格 JSON："
                '{"job_title":"岗位名称","company":"招聘公司名称，JD未提及则留空字符串",'
                '"key_requirements":["职责或要求"],'
                '"keywords":["技能关键词","工具","业务词"],"summary":"一句话概括"}'
                " keywords 至少 5 个，来自 JD 原文。company 禁止填「未知」。"
            ),
        },
        {"role": "user", "content": f"JD：\n\n{jd}"},
    ]
    raw = await chat_completion(messages, temperature=0.2)
    return _parse_json(raw)


STRUCTURED_SCHEMA = """
"structured": {
  "match_points": [
    "一句完整的匹配要点，15~40字，必须能在原简历找到依据，禁止截断半句，禁止整段粘贴"
  ],
  "highlight_terms": [
    "原简历正文中逐字出现的匹配词/短语，用于正文高亮，3~8个"
  ]
}
"""


async def generate_resume_versions(
    jd: str,
    resume_content: str,
    jd_analysis: dict,
) -> tuple[list[dict], str]:
    """完整保留原文，仅提取匹配要点靠前展示 + 正文高亮。"""
    preserved = parse_resume_preserve(resume_content)

    system_prompt = (
        "你是资深简历优化顾问。任务：在【完整保留原简历】前提下，针对 JD 标注匹配点，生成 2~3 个版本。"
        "\n\n必须遵守："
        "\n1. 禁止改写、删减原简历任何段落（含个人优势、工作经历）"
        "\n2. 禁止编造：JD 有但简历没有的内容不得写入"
        "\n3. 仅输出 match_points（3~5 条）与 highlight_terms（3~8 个）"
        "\n4. match_points：每条必须是完整短句（15~40字），概括与 JD 最相关的经历/技能；禁止超长段落、禁止半截句子、禁止省略号"
        "\n5. highlight_terms：原简历中真实存在、与 JD 匹配的词或短语，用于后端正文高亮"
        "\n6. 不要输出 summary/experiences 等字段"
        "\n7. gap_analysis 单独说明 JD 有而简历缺什么"
        "\n8. version_name 体现匹配角度；match_score 为 0~1"
        "\n9. highlights 字段说明本版本为何这样排序要点"
        "\n\n输出严格 JSON："
        '{"gap_analysis":"差距说明",'
        '"versions":[{"version_name":"字符串","role_type":"v1|v2|v3",'
        '"match_score":0.85,"match_reason":"字符串",'
        '"highlights":["说明1","说明2"],'
        + STRUCTURED_SCHEMA
        + "}]}"
    )

    user_content = (
        f"【JD 解析】\n{json.dumps(jd_analysis, ensure_ascii=False)}\n\n"
        f"【完整 JD】\n{jd}\n\n"
        f"【原简历全文（禁止改写）】\n{preserved.get('full_text') or resume_content}\n\n"
        "请输出 gap_analysis 与 2~3 个版本。每个版本仅含 match_points 与 highlight_terms。"
        "match_points 务必是完整短句，不要粘贴超长原文。"
    )

    last_error: Exception | None = None
    for attempt in range(2):
        extra = ""
        if attempt == 1:
            extra = (
                "\n\n上次不合格：match_points 须来自原简历且至少2条；"
                "highlight_terms 须逐字出现在原文；禁止改写正文。"
            )
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content + extra},
        ]
        raw = await chat_completion(messages, temperature=0.3 if attempt == 0 else 0.2)
        data = _parse_json(raw)
        gap = (data.get("gap_analysis") or "").strip()
        versions_raw = data.get("versions") or []

        normalized: list[dict] = []
        for i, v in enumerate(versions_raw[:3]):
            if v.get("match_score") is None:
                raise DeepSeekError("模型未返回 match_score")
            score = max(0.0, min(1.0, float(v["match_score"])))
            llm_structured = v.get("structured") or {}
            if not llm_structured.get("match_points") and v.get("highlights"):
                llm_structured["match_points"] = v.get("highlights")
            structured = merge_preserved_version(preserved, llm_structured)
            resume_text = structured_to_text(structured)
            normalized.append(
                {
                    "role_type": v.get("role_type") or f"v{i + 1}",
                    "version_name": (v.get("version_name") or f"版本 {i + 1}").strip(),
                    "match_score": score,
                    "match_reason": (v.get("match_reason") or "").strip(),
                    "highlights": [str(h).strip() for h in (v.get("highlights") or []) if str(h).strip()],
                    "structured": structured,
                    "resume": resume_text,
                }
            )

        try:
            _validate_versions(normalized, preserved)
            normalized.sort(key=lambda x: x["match_score"], reverse=True)
            return normalized, gap
        except DeepSeekError as exc:
            last_error = exc
            continue

    raise last_error or DeepSeekError("生成失败，请重试")
