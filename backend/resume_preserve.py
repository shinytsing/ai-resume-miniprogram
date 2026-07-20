from __future__ import annotations

import re
from typing import Any

from resume_layout import SECTION_MARKERS, normalize_resume_text, parse_sections_structured
from resume_template import text_to_structured


def _infer_person_name(full_text: str) -> str:
    """从 PDF 解析乱序文本中尽力提取姓名。"""
    for line in (full_text or "").splitlines():
        line = line.strip()
        m = re.match(r"^([\u4e00-\u9fff·]{2,4})[男女]?", line)
        if m and 2 <= len(m.group(1)) <= 4:
            name = m.group(1)
            if name not in SECTION_MARKERS and "公司" not in name:
                return name
        if 2 <= len(line) <= 6 and re.fullmatch(r"[\u4e00-\u9fff·]{2,6}", line):
            if line not in SECTION_MARKERS:
                return line
    return ""


def _parse_header_fields(header_text: str, base: dict[str, Any]) -> dict[str, str]:
    """从头部原文解析姓名、联系方式、当前岗位等，尽量保留 PDF 提取顺序。"""
    # 先按 | 和换行拆开，避免 PDF 软换行粘连
    raw = re.sub(r"[ \t]+", " ", header_text or "")
    chunks = re.split(r"[\n|]+", raw)
    lines = [ln.strip(" ·") for ln in chunks if ln.strip(" ·")]

    name = ""
    contact_parts: list[str] = []
    years_exp = (base.get("years_exp") or "").strip()
    job_intent = (base.get("job_intent") or "").strip()
    extra_lines: list[str] = []

    for line in lines:
        if line in SECTION_MARKERS:
            continue
        # 姓名可能粘在「张三男」这类无分隔写法
        m_name = re.match(r"^([\u4e00-\u9fff·]{2,4})([男女])?$", line)
        if not name and m_name:
            name = m_name.group(1)
            if m_name.group(2):
                contact_parts.append(m_name.group(2))
            continue
        if not name and re.fullmatch(r"[\u4e00-\u9fff·]{2,6}", line):
            name = line
            continue
        if "求职意向" in line:
            job_intent = job_intent or line.split("：", 1)[-1].strip() or line
            continue
        if "年" in line and "经验" in line:
            years_exp = years_exp or line
            continue
        if re.search(r"\d{7,}", line) or "@" in line or "岁" in line or line in {"男", "女"}:
            contact_parts.append(line)
            continue
        if "年龄" in line:
            contact_parts.append(line)
            continue
        extra_lines.append(line)

    if not name:
        name = _infer_person_name(header_text) or (base.get("name") or "").strip()
        if name and ("有限公司" in name or name in SECTION_MARKERS):
            name = _infer_person_name(header_text)

    contact_line = " | ".join(dict.fromkeys(p for p in contact_parts if p))
    if not contact_line:
        contact_line = re.sub(r"\s*\|\s*", " | ", (base.get("contact_line") or "").strip()).strip(" |")

    return {
        "name": name or "",
        "contact_line": contact_line,
        "years_exp": years_exp,
        "job_intent": job_intent,
        "header_extra": "\n".join(extra_lines).strip(),
    }


def parse_resume_preserve(text: str) -> dict[str, Any]:
    """切分头部、摘要、正文；正文从「工作经历」起原样保留。"""
    text = normalize_resume_text((text or "").strip())
    base = text_to_structured(text)

    original_summary = ""
    header_text = ""
    work_body = text

    m_advantage = re.search(r"(?:^|\n)个人优势\s*\n", text)
    m_work = re.search(r"(?:^|\n)工作经历\s*\n", text)

    if m_advantage:
        header_text = text[: m_advantage.start()].strip()
    if m_advantage and m_work and m_advantage.start() < m_work.start():
        original_summary = text[m_advantage.end() : m_work.start()].strip()
        work_body = text[m_work.start() :].strip()
    elif m_work:
        work_body = text[m_work.start() :].strip()
        original_summary = (base.get("summary") or "").strip()
    elif m_advantage:
        original_summary = text[m_advantage.end() :].strip()
        work_body = ""

    if not work_body:
        work_body = text

    header_fields = _parse_header_fields(header_text, base)
    if not header_fields["name"]:
        inferred = _infer_person_name(text)
        if inferred:
            header_fields["name"] = inferred

    return {
        **header_fields,
        "original_summary": original_summary,
        "header_text": header_text,
        "work_body": work_body,
        "body_text": work_body,
        "skills": base.get("skills") or [],
        "full_text": text,
    }


def build_display_text(preserved: dict[str, Any], match_points: list[str] | None = None) -> str:
    """生成完整展示文本：匹配要点靠前，个人优势保持原文，正文不动。"""
    summary = (preserved.get("original_summary") or "").strip()
    parts: list[str] = []

    if preserved.get("header_text"):
        parts.append(preserved["header_text"])

    points = [p.strip() for p in (match_points or []) if p and str(p).strip()]
    if points:
        parts.append("匹配要点")
        parts.extend([f"• {p}" for p in points])

    if summary:
        parts.extend(["个人优势", summary])

    work_body = (preserved.get("work_body") or preserved.get("body_text") or "").strip()
    if work_body:
        parts.append(work_body)

    if parts:
        return "\n\n".join(parts).strip()
    return preserved.get("full_text") or ""


def _trim_at_sentence(text: str, max_len: int = 40) -> str:
    """压成完整短句：优先句号/逗号，避免砍断英文单词，禁止省略号。"""
    text = re.sub(r"\s+", " ", (text or "").strip())
    text = re.sub(r"^[●•\-★·*]+\s*", "", text)
    text = re.sub(r"^\d+[.、)]\s*", "", text)
    if not text:
        return ""

    def _finalize(s: str) -> str:
        s = (s or "").strip()
        if not s:
            return ""
        if re.search(r"[A-Za-z0-9]$", s):
            m = re.search(r"^(.*?)([A-Za-z0-9+./#_-]+)$", s)
            if m and len(m.group(1).rstrip(" ：:，,、")) >= 10:
                s = m.group(1).rstrip(" ：:，,、")
        if not s.endswith(("。", "！", "？")):
            s = s.rstrip("，,、;；：: ") + "。"
        return s

    if "：" in text or ":" in text:
        parts = re.split(r"[:：]", text, maxsplit=1)
        if len(parts) == 2:
            label, rest = parts[0].strip(), parts[1].strip()
            if 12 <= len(rest) <= max_len:
                return _finalize(rest)
            if len(rest) > max_len and 2 <= len(label) <= 16:
                # 仅压缩冒号后内容，避免递归再次处理同一标签
                rest_body = rest
                if len(rest_body) > max_len - 2:
                    chunk = rest_body[: max_len]
                    cut_pos = -1
                    for sep in ("。", "；", "，", ",", "、"):
                        pos = chunk.rfind(sep)
                        if pos >= 8:
                            cut_pos = pos
                            break
                    if cut_pos > 0:
                        rest_body = chunk[:cut_pos]
                    else:
                        rest_body = chunk
                        while rest_body and re.search(r"[A-Za-z0-9]$", rest_body) and len(rest_body) > 10:
                            rest_body = rest_body[:-1]
                candidate = f"{label}：{rest_body}"
                return _finalize(candidate)
            text = rest if len(rest) >= 12 else text

    if len(text) <= max_len:
        return _finalize(text)

    chunk = text[: max_len + 10]
    for sep in ("。", "；", "！", "？"):
        pos = chunk.find(sep)
        if 8 <= pos <= max_len + 2:
            return chunk[: pos + 1]
    for sep in ("，", ",", "、"):
        pos = chunk.rfind(sep)
        if 10 <= pos <= max_len:
            return _finalize(chunk[:pos])
    cut = text[:max_len]
    while cut and re.search(r"[A-Za-z0-9]$", cut) and len(cut) > 12:
        cut = cut[:-1]
    return _finalize(cut)


def _is_weak_point(point: str) -> bool:
    """过滤章节标题、过短标签等劣质要点。"""
    s = (point or "").strip()
    if not s or len(s) < 10:
        return True
    if s in SECTION_MARKERS or s in {"内容:", "业绩:", "具体工作内容："}:
        return True
    if re.fullmatch(r"\d+[.、)].{0,24}", s):
        return True
    if re.match(r"^(业务背景|业务目标|具体工作内容|内容|业绩)[:：]", s) and len(s) < 28:
        return True
    if len(s) <= 16 and not re.search(r"[。；，、：:]", s):
        return True
    return False


def _iter_source_sentences(source_text: str) -> list[str]:
    """把正文拆成可用于匹配要点的短句。"""
    sentences: list[str] = []
    for line in (source_text or "").splitlines():
        raw = line.strip().lstrip("●•*- ")
        raw = re.sub(r"^\d+[.、)]\s*", "", raw)
        if not raw:
            continue
        parts = re.split(r"(?<=[。；！？])", raw)
        for part in parts:
            part = re.sub(r"\s+", " ", part).strip()
            if part:
                sentences.append(part)
            if len(part) > 48 and "。" not in part:
                for sub in re.split(r"[，,]", part):
                    sub = sub.strip()
                    if len(sub) >= 12:
                        sentences.append(sub)
    return sentences


def _extract_highlight_lines(source_text: str, terms: list[str], limit: int = 4) -> list[str]:
    """从正文提取含匹配词的代表性短句。"""
    if not source_text or not terms:
        return []
    picked: list[str] = []
    seen: set[str] = set()
    for raw in _iter_source_sentences(source_text):
        if _is_weak_point(raw):
            continue
        if any(t and len(t) >= 2 and t in raw for t in terms):
            point = _trim_at_sentence(raw, 40)
            if _is_weak_point(point):
                continue
            key = re.sub(r"\s+", "", point)[:16]
            if point in seen or key in seen:
                continue
            seen.add(point)
            seen.add(key)
            picked.append(point)
        if len(picked) >= limit:
            break
    return picked


def filter_match_points(points: list[Any], source_text: str, min_len: int = 10) -> list[str]:
    """只保留原简历可追溯、约 15~40 字的完整短句。"""
    if not source_text:
        return []
    norm_source = re.sub(r"\s+", "", source_text)
    sentences = _iter_source_sentences(source_text)
    seen: set[str] = set()
    result: list[str] = []
    for raw in points or []:
        point = re.sub(r"^[•\-*\d.、)\s]+", "", str(raw).strip())
        point = re.sub(r"\s+", " ", point)
        if _is_weak_point(point):
            continue
        norm_point = re.sub(r"\s+", "", point)
        grounded = point in source_text or (len(norm_point) >= min_len and norm_point in norm_source)
        if not grounded:
            core = norm_point[:24]
            replaced = ""
            if len(core) >= 10:
                candidates = [s for s in sentences if core[:16] in re.sub(r"\s+", "", s)]
                if candidates:
                    replaced = min(candidates, key=len)
            if not replaced:
                continue
            point = replaced
        point = _trim_at_sentence(point, 40)
        if _is_weak_point(point):
            continue
        key = re.sub(r"\s+", "", point)[:16]
        if point in seen or key in seen:
            continue
        seen.add(point)
        seen.add(key)
        result.append(point)
    return result[:4]


def compress_summary(summary: str, max_lines: int = 4, max_line_len: int = 56) -> str:
    """压缩个人优势为少量精炼短句。"""
    text = re.sub(r"\s+", " ", (summary or "").strip())
    if not text:
        return ""
    # 按句号拆，保留信息密度高的句子
    parts = [p.strip() for p in re.split(r"(?<=[。；！？])", text) if p and p.strip()]
    if not parts:
        parts = [text]
    scored: list[tuple[int, str]] = []
    keywords = ("AI", "自动化", "Python", "测试", "质量", "平台", "效率", "性能", "服务端", "接口", "社交")
    for p in parts:
        score = sum(1 for k in keywords if k in p) * 10 + min(len(p), 40)
        scored.append((score, _trim_at_sentence(p, max_line_len)))
    scored.sort(key=lambda x: -x[0])
    picked = []
    seen: set[str] = set()
    for _, line in scored:
        if not line or line in seen:
            continue
        seen.add(line)
        picked.append(line)
        if len(picked) >= max_lines:
            break
    # 尽量保持原文顺序
    ordered = [p for p in parts if _trim_at_sentence(p, max_line_len) in picked]
    if not ordered:
        ordered = picked
    return "\n".join(_trim_at_sentence(p, max_line_len) for p in ordered[:max_lines])


def compress_bullets(bullets: list[Any], max_n: int = 6, max_len: int = 58) -> list[str]:
    """压缩经历要点：去弱项、去重、限长限条。"""
    cleaned: list[str] = []
    seen: set[str] = set()
    skip_prefix = ("业务背景", "内容:", "具体工作内容")
    for b in bullets or []:
        text = str(b.get("text") if isinstance(b, dict) else b).strip()
        text = re.sub(r"^[●•\-★·*]+\s*", "", text)
        text = re.sub(r"^\d+[.、)]\s*", "", text)
        text = re.sub(r"\s+", " ", text)
        if not text or any(text.startswith(p) for p in skip_prefix):
            continue
        if text.startswith("业务目标") and len(text) < 40:
            continue
        text = _trim_at_sentence(text, max_len)
        key = re.sub(r"\s+", "", text)[:18]
        if not text or key in seen:
            continue
        seen.add(key)
        cleaned.append(text)
    # 优先含成果/技术词的条目
    def score(t: str) -> int:
        s = 0
        for k in ("AI", "Python", "自动化", "效率", "接口", "性能", "平台", "CI", "质量", "Jmeter", "Selenium"):
            if k in t:
                s += 3
        if re.search(r"\d+%", t):
            s += 4
        return s
    cleaned.sort(key=score, reverse=True)
    top = cleaned[:max_n]
    # 恢复较自然顺序：按原文出现
    order = {re.sub(r"\s+", "", t)[:18]: i for i, t in enumerate(cleaned)}
    top.sort(key=lambda t: order.get(re.sub(r"\s+", "", t)[:18], 99))
    return top


def filter_highlight_terms(terms: list[Any], source_text: str) -> list[str]:
    """只保留原文中真实出现、且来自简历（非 JD 臆造）的高亮词。"""
    if not source_text:
        return []
    seen: set[str] = set()
    result: list[str] = []
    for raw in terms or []:
        term = str(raw).strip()
        if len(term) < 2 or term in seen:
            continue
        if term in source_text:
            seen.add(term)
            result.append(term)
    result.sort(key=len, reverse=True)
    return result


def merge_preserved_version(
    preserved: dict[str, Any],
    llm_version: dict[str, Any],
) -> dict[str, Any]:
    """填充固定模版：结构化经历/教育 + 匹配要点高亮，不改写原文语义。"""
    summary = (preserved.get("original_summary") or "").strip()
    work_body = (preserved.get("work_body") or preserved.get("body_text") or "").strip()
    source_text = preserved.get("full_text") or work_body

    match_points = filter_match_points(
        llm_version.get("match_points") or llm_version.get("highlights") or [],
        source_text,
    )
    highlight_terms = filter_highlight_terms(
        llm_version.get("highlight_terms") or [],
        source_text,
    )
    if len(match_points) < 4 and highlight_terms:
        extras = _extract_highlight_lines(source_text, highlight_terms, limit=4)
        seen = {re.sub(r"\s+", "", p)[:16] for p in match_points}
        for extra in extras:
            key = re.sub(r"\s+", "", extra)[:16]
            if key in seen:
                continue
            match_points.append(extra)
            seen.add(key)
            if len(match_points) >= 4:
                break
    if len(match_points) < 2 and highlight_terms:
        match_points = [f"熟悉 {t}" for t in highlight_terms[:4] if t in source_text]

    sections = parse_sections_structured(work_body or source_text)
    experiences = sections.get("experiences") or []
    projects = sections.get("projects") or []
    education = sections.get("education") or []
    skills = sections.get("skills") or preserved.get("skills") or []

    # 若正文未能切出经历，保留 work_body 兜底
    use_template = bool(experiences or education or projects)

    name = (llm_version.get("name") or preserved.get("name") or "").strip()
    if not name or "有限公司" in name or re.search(r"\d{4}", name):
        inferred = _infer_person_name(preserved.get("full_text") or "")
        if inferred:
            name = inferred

    structured: dict[str, Any] = {
        "name": name,
        "contact_line": (llm_version.get("contact_line") or preserved.get("contact_line") or "").strip(),
        "job_intent": (llm_version.get("job_intent") or preserved.get("job_intent") or "").strip(),
        "years_exp": (llm_version.get("years_exp") or preserved.get("years_exp") or "").strip(),
        "header_extra": preserved.get("header_extra") or "",
        "header_text": preserved.get("header_text") or "",
        "summary": summary,
        "match_points": match_points,
        "experiences": experiences,
        "projects": projects,
        "education": education,
        "skills": skills,
        "work_body": "" if use_template else work_body,
        "body_text": "" if use_template else work_body,
        "highlight_terms": highlight_terms,
        "preserve_mode": False,
        "template_mode": True,
    }
    structured["display_text"] = build_display_text(
        {**preserved, "work_body": work_body},
        match_points,
    )

    if not structured["name"] and preserved.get("name"):
        structured["name"] = preserved["name"]

    return structured
