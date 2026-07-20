from __future__ import annotations

import html
import re
import uuid
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image,
    ListFlowable,
    ListItem,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from config import ASSETS_DIR, EXPORTS_DIR, PUBLIC_BASE_URL
from export_service import _find_cjk_font
from resume_layout import SECTION_MARKERS, normalize_resume_text, try_parse_entry


def _public_url(folder: str, filename: str) -> str:
    return f"{PUBLIC_BASE_URL.rstrip('/')}/{folder}/{filename}"


def _register_font() -> str:
    font_name = "ResumeCJK"
    if font_name in pdfmetrics.getRegisteredFontNames():
        return font_name
    font_path = _find_cjk_font()
    if font_path:
        pdfmetrics.registerFont(TTFont(font_name, font_path, subfontIndex=0))
        return font_name
    return "Helvetica"


def _clean_text(text: Any) -> str:
    """压缩多余空白，避免 PDF 字距被撑开。"""
    s = str(text or "")
    s = s.replace("\u3000", " ").replace("\xa0", " ")
    s = re.sub(r"[ \t\r\f\v]+", " ", s)
    # 去掉中文之间的多余空格（PDF 抽取常见问题）
    s = re.sub(r"(?<=[\u4e00-\u9fff]) +(?=[\u4e00-\u9fff])", "", s)
    s = re.sub(r" *\n *", "\n", s)
    return s.strip()


def _split_summary_lines(summary: str) -> list[str]:
    """按句号拆成短段，保持紧凑。"""
    text = _clean_text(summary)
    if not text:
        return []
    parts = [p.strip() for p in re.split(r"(?<=[。；;！？])", text) if p and p.strip()]
    return parts or [text]


def _p(text: Any) -> str:
    return html.escape(_clean_text(text)).replace("\n", "<br/>")


def _apply_highlights(text: str, terms: list[str]) -> str:
    """在已转义文本上对原文存在的匹配词高亮（蓝色加粗）。"""
    if not text or not terms:
        return _p(text)
    raw = _clean_text(text)
    placeholders: list[tuple[str, str]] = []
    masked = raw
    for i, term in enumerate(sorted({_clean_text(t) for t in terms if t}, key=len, reverse=True)):
        if not term or term not in masked:
            continue
        token = f"@@HL{i}@@"
        placeholders.append((token, term))
        masked = masked.replace(term, token)
    escaped = html.escape(masked).replace("\n", "<br/>")
    for token, term in placeholders:
        safe = html.escape(term)
        escaped = escaped.replace(token, f'<b><font color="#007AFF">{safe}</font></b>')
    return escaped


def _bullet_text(item: Any) -> str:
    if isinstance(item, dict):
        return str(item.get("text") or item.get("content") or "").strip()
    return str(item or "").strip()


def _line_should_highlight(line: str, terms: list[str], match_points: list[str]) -> bool:
    if not line:
        return False
    for point in match_points or []:
        if point and (point in line or line in point):
            return True
    for term in terms or []:
        if term and len(term) >= 2 and term in line:
            return True
    return False


def _render_paragraph(story: list, styles: dict, line: str, terms: list[str], match_points: list[str], *, force: bool = False) -> None:
    if force or _line_should_highlight(line, terms, match_points):
        story.append(Paragraph(_apply_highlights(line, terms), styles["bullet"]))
    else:
        story.append(Paragraph(_p(line), styles["body"]))


def _bullet_highlight(item: Any) -> bool:
    if isinstance(item, dict):
        return bool(item.get("highlight"))
    return False


def structured_to_text(data: dict[str, Any]) -> str:
    if (data.get("display_text") or "").strip():
        return data["display_text"].strip()

    lines: list[str] = []
    name = data.get("name") or ""
    if name:
        lines.append(name)
    contact = data.get("contact_line") or ""
    if contact:
        lines.append(contact)
    intent = data.get("job_intent") or ""
    years = data.get("years_exp") or ""
    if intent or years:
        lines.append(" | ".join(x for x in [years, f"求职意向：{intent}" if intent else ""] if x))

    summary = (data.get("summary") or "").strip()
    if summary:
        lines.extend(["", "个人优势", summary])

    body_text = (data.get("body_text") or "").strip()
    if body_text:
        lines.extend(["", body_text])
        return "\n".join(lines).strip()

    for exp in data.get("experiences") or []:
        if not lines or lines[-1] != "工作经历":
            lines.extend(["", "工作经历"])
        header = "  ".join(
            x for x in [exp.get("company") or "", exp.get("role") or "", exp.get("period") or ""] if x
        )
        if header:
            lines.append(header)
        for b in exp.get("bullets") or []:
            text = _bullet_text(b)
            if text:
                prefix = "★ " if _bullet_highlight(b) else "- "
                lines.append(f"{prefix}{text}")

    for p in data.get("projects") or []:
        if not lines or lines[-1] != "项目经历":
            lines.extend(["", "项目经历"])
        header = "  ".join(x for x in [p.get("name") or "", p.get("role") or "", p.get("period") or ""] if x)
        if header:
            lines.append(header)
        for b in p.get("bullets") or []:
            text = _bullet_text(b)
            if text:
                prefix = "★ " if _bullet_highlight(b) else "- "
                lines.append(f"{prefix}{text}")

    for e in data.get("education") or []:
        if not lines or lines[-1] != "教育经历":
            lines.extend(["", "教育经历"])
        line = "  ".join(x for x in [e.get("school") or "", e.get("degree") or "", e.get("period") or ""] if x)
        if line:
            lines.append(line)

    skills = data.get("skills") or []
    if skills:
        lines.extend(["", "专业技能", "、".join(str(s) for s in skills if s)])

    return "\n".join(lines).strip()


def text_to_structured(text: str) -> dict[str, Any]:
    """纯文本尽力解析为结构化字段，供导出排版。"""
    lines = [ln.strip() for ln in text.splitlines()]
    lines = [ln for ln in lines if ln]
    if not lines:
        return {"name": "简历", "summary": text or ""}

    structured: dict[str, Any] = {
        "name": "",
        "contact_line": "",
        "job_intent": "",
        "years_exp": "",
        "summary": "",
        "experiences": [],
        "projects": [],
        "education": [],
        "skills": [],
    }

    section = "header"
    current_exp: dict[str, Any] | None = None
    current_proj: dict[str, Any] | None = None

    section_markers = {
        "个人优势": "summary",
        "工作经历": "experiences",
        "项目经历": "projects",
        "教育经历": "education",
        "专业技能": "skills",
    }

    for i, line in enumerate(lines):
        if line in section_markers:
            section = section_markers[line]
            current_exp = None
            current_proj = None
            continue

        if section == "header" and not structured["name"]:
            structured["name"] = line
            continue
        if section == "header" and not structured["contact_line"] and ("|" in line or "@" in line or re.search(r"\d{7,}", line)):
            structured["contact_line"] = line
            continue
        if section == "header" and "求职意向" in line:
            structured["job_intent"] = line.split("：", 1)[-1].strip()
            continue
        if section == "header" and "年" in line and "经验" in line:
            structured["years_exp"] = line
            continue

        if section == "summary":
            structured["summary"] += (line + " ") if structured["summary"] else line
            continue

        if section == "skills":
            parts = re.split(r"[、,，;；]", line)
            structured["skills"].extend([p.strip() for p in parts if p.strip()])
            continue

        if section in ("experiences", "projects"):
            if line.startswith("-") or line.startswith("•"):
                bullet = line.lstrip("-• ").strip()
                if section == "experiences" and current_exp is not None:
                    current_exp.setdefault("bullets", []).append(bullet)
                elif section == "projects" and current_proj is not None:
                    current_proj.setdefault("bullets", []).append(bullet)
                continue

            block = {"company" if section == "experiences" else "name": "", "role": "", "period": "", "bullets": []}
            if section == "experiences":
                current_exp = block
                structured["experiences"].append(current_exp)
            else:
                current_proj = block
                structured["projects"].append(current_proj)

            parts = re.split(r"\s{2,}|\t", line)
            if len(parts) >= 3:
                block[list(block.keys())[0]] = parts[0]
                block["role"] = parts[1]
                block["period"] = parts[2]
            elif len(parts) == 2:
                block[list(block.keys())[0]] = parts[0]
                block["period"] = parts[1]
            else:
                block[list(block.keys())[0]] = line
            continue

        if section == "education":
            parts = re.split(r"\s{2,}|\t", line)
            edu = {"school": parts[0] if parts else line, "degree": parts[1] if len(parts) > 1 else "", "period": parts[2] if len(parts) > 2 else ""}
            structured["education"].append(edu)

    structured["summary"] = structured["summary"].strip()
    if not structured["name"] and lines:
        structured["name"] = lines[0]
    return structured


def _styles(font_name: str) -> dict[str, ParagraphStyle]:
    return {
        "name": ParagraphStyle(
            "name",
            fontName=font_name,
            fontSize=18,
            leading=22,
            textColor=colors.HexColor("#1D1D1F"),
            alignment=TA_LEFT,
            spaceAfter=4,
        ),
        "contact": ParagraphStyle(
            "contact",
            fontName=font_name,
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#636366"),
            alignment=TA_LEFT,
            spaceAfter=1,
        ),
        "meta": ParagraphStyle(
            "meta",
            fontName=font_name,
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#007AFF"),
            alignment=TA_LEFT,
            spaceAfter=1,
        ),
        "section": ParagraphStyle(
            "section",
            fontName=font_name,
            fontSize=10.5,
            leading=13,
            textColor=colors.HexColor("#007AFF"),
            alignment=TA_LEFT,
            spaceBefore=6,
            spaceAfter=2,
            leftIndent=0,
        ),
        "body": ParagraphStyle(
            "body",
            fontName=font_name,
            fontSize=9,
            leading=12.5,
            textColor=colors.HexColor("#3A3A3C"),
            alignment=TA_LEFT,
            spaceAfter=2,
            wordWrap="CJK",
        ),
        "block_title": ParagraphStyle(
            "block_title",
            fontName=font_name,
            fontSize=9.5,
            leading=12,
            textColor=colors.HexColor("#1D1D1F"),
            alignment=TA_LEFT,
            spaceBefore=1,
            spaceAfter=0,
        ),
        "block_period": ParagraphStyle(
            "block_period",
            fontName=font_name,
            fontSize=8,
            leading=11,
            textColor=colors.HexColor("#86868B"),
            alignment=2,
        ),
        "bullet": ParagraphStyle(
            "bullet",
            fontName=font_name,
            fontSize=8.5,
            leading=12,
            textColor=colors.HexColor("#3A3A3C"),
            alignment=TA_LEFT,
            leftIndent=0,
            firstLineIndent=0,
            bulletIndent=0,
            spaceBefore=0,
            spaceAfter=0,
            wordWrap="CJK",
        ),
        "match": ParagraphStyle(
            "match",
            fontName=font_name,
            fontSize=8.5,
            leading=12,
            textColor=colors.HexColor("#007AFF"),
            alignment=TA_LEFT,
            leftIndent=0,
            spaceAfter=1,
            wordWrap="CJK",
        ),
    }



def _section_title(story: list, styles: dict[str, ParagraphStyle], title: str) -> None:
    story.append(Paragraph(f"<b>{_p(title)}</b>", styles["section"]))
    rule = Table([[""]], colWidths=[170 * mm], rowHeights=[0.4])
    rule.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#D1D1D6"))]))
    story.append(rule)
    story.append(Spacer(1, 1))


def _render_match_points(story: list, styles: dict[str, ParagraphStyle], points: list[str], terms: list[str]) -> None:
    if not points:
        return
    _section_title(story, styles, "匹配要点")
    for point in points:
        safe = _apply_highlights(point, terms).replace("<br/>", " ")
        story.append(Paragraph(f"• {safe}", styles["match"]))
    story.append(Spacer(1, 2))


def _decorate_bullets(bullets: list[Any], highlight_terms: list[str]) -> list[Any]:
    decorated: list[Any] = []
    for b in bullets or []:
        text = _bullet_text(b)
        if not text:
            continue
        hit = any(t and len(t) >= 2 and t in text for t in (highlight_terms or []))
        if isinstance(b, dict):
            item = dict(b)
            item["text"] = text
            item["highlight"] = item.get("highlight") or hit
            decorated.append(item)
        else:
            decorated.append({"text": text, "highlight": hit})
    return decorated


def _add_block(
    story: list,
    styles: dict[str, ParagraphStyle],
    left: str,
    role: str,
    period: str,
    bullets: list[str],
    highlight_terms: list[str] | None = None,
) -> None:
    left_text = _p(left)
    role_text = _p(role)
    title = f"{left_text} · {role_text}" if role_text else left_text
    period_text = _p(period)

    row = Table(
        [[Paragraph(f"<b>{title}</b>", styles["block_title"]), Paragraph(period_text, styles["block_period"])]],
        colWidths=[125 * mm, 45 * mm],
    )
    row.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
            ]
        )
    )
    story.append(row)

    items_src = _decorate_bullets(bullets, highlight_terms or [])
    if items_src:
        terms = highlight_terms or []
        for b in items_src:
            btext = _bullet_text(b)
            if not btext:
                continue
            story.append(Paragraph(f"• {_apply_highlights(btext, terms)}", styles["bullet"]))
        story.append(Spacer(1, 2))


def _render_template_sections(
    story: list,
    styles: dict[str, ParagraphStyle],
    structured: dict[str, Any],
    highlight_terms: list[str],
) -> None:
    summary = _clean_text(structured.get("summary") or "")
    if summary:
        _section_title(story, styles, "个人优势")
        lines = [ln.strip() for ln in summary.splitlines() if ln.strip()]
        if not lines:
            lines = _split_summary_lines(summary)
        for line in lines[:5]:
            story.append(Paragraph(_apply_highlights(line, highlight_terms), styles["body"]))
        story.append(Spacer(1, 1))

    exps = structured.get("experiences") or []
    if exps:
        _section_title(story, styles, "工作经历")
        for exp in exps:
            _add_block(
                story,
                styles,
                exp.get("company") or "",
                exp.get("role") or "",
                exp.get("period") or "",
                exp.get("bullets") or [],
                highlight_terms,
            )

    projs = structured.get("projects") or []
    if projs:
        _section_title(story, styles, "项目经历")
        for p in projs:
            _add_block(
                story,
                styles,
                p.get("name") or "",
                p.get("role") or "",
                p.get("period") or "",
                p.get("bullets") or [],
                highlight_terms,
            )

    edus = structured.get("education") or []
    if edus:
        _section_title(story, styles, "教育经历")
        for e in edus:
            _add_block(
                story,
                styles,
                e.get("school") or "",
                e.get("degree") or "",
                e.get("period") or "",
                e.get("bullets") or [],
                highlight_terms,
            )

    skills = structured.get("skills") or []
    if skills:
        _section_title(story, styles, "专业技能")
        story.append(
            Paragraph(_apply_highlights("、".join(str(s) for s in skills if s), highlight_terms), styles["body"])
        )


def _is_bullet_line(line: str) -> bool:
    return bool(
        line.startswith(("●", "•", "-", "★", "·", "*"))
        or re.match(r"^\d+[.、)]", line)
    )


def _add_body_text(
    story: list,
    styles: dict[str, ParagraphStyle],
    body_text: str,
    highlight_terms: list[str],
    match_points: list[str] | None = None,
) -> None:
    """保留模式：章节 + 公司/教育条目表头 + 正文段落。"""
    points = match_points or []
    normalized = normalize_resume_text(body_text)
    lines = [ln.strip() for ln in normalized.splitlines()]
    i = 0
    current_section = ""

    while i < len(lines):
        line = lines[i]
        if not line:
            i += 1
            continue

        if line in SECTION_MARKERS:
            current_section = line
            story.append(Spacer(1, 6))
            _section_title(story, styles, line)
            i += 1
            continue

        entry = try_parse_entry(lines, i, current_section)
        if entry:
            org, role, period, next_i = entry
            _add_block(story, styles, org, role, period, [], highlight_terms)
            story.append(Spacer(1, 4))
            i = next_i
            continue

        if line in {"内容:", "业绩:", "具体工作内容："}:
            story.append(Paragraph(f"<b>{_p(line)}</b>", styles["block_title"]))
            i += 1
            continue

        para_lines: list[str] = []
        while i < len(lines):
            cur = lines[i]
            if not cur:
                i += 1
                break
            if cur in SECTION_MARKERS:
                break
            if cur in {"内容:", "业绩:", "具体工作内容："}:
                break
            if try_parse_entry(lines, i, current_section):
                break
            para_lines.append(cur)
            i += 1

        for raw in para_lines:
            _render_paragraph(story, styles, raw, highlight_terms, points)


def _build_story(structured: dict[str, Any], photo_path: str | None) -> list:
    font_name = _register_font()
    styles = _styles(font_name)
    story: list = []

    name = structured.get("name") or "简历"
    contact = structured.get("contact_line") or ""
    meta_parts = []
    if structured.get("years_exp"):
        meta_parts.append(str(structured.get("years_exp")))
    if structured.get("job_intent"):
        meta_parts.append(f"求职意向：{structured.get('job_intent')}")
    meta = " · ".join(meta_parts)
    header_extra = (structured.get("header_extra") or "").strip()

    info_block = [
        Paragraph(f"<b>{_p(name)}</b>", styles["name"]),
        Paragraph(_p(contact), styles["contact"]) if contact else Spacer(1, 1),
    ]
    if header_extra:
        info_block.append(Paragraph(_p(header_extra), styles["contact"]))
    if meta:
        info_block.append(Paragraph(_p(meta), styles["meta"]))

    if photo_path and Path(photo_path).exists():
        try:
            photo = Image(str(photo_path), width=22 * mm, height=28 * mm)
            photo.hAlign = "LEFT"
            header = Table([[photo, info_block]], colWidths=[26 * mm, 139 * mm])
            header.setStyle(
                TableStyle(
                    [
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 0),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                        ("TOPPADDING", (0, 0), (-1, -1), 0),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                    ]
                )
            )
            story.append(header)
        except Exception:
            story.extend(info_block)
    else:
        story.extend(info_block)

    story.append(Spacer(1, 4))
    accent = Table([[""]], colWidths=[165 * mm], rowHeights=[1.5])
    accent.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#007AFF"))]))
    story.append(accent)
    story.append(Spacer(1, 3))

    highlight_terms = structured.get("highlight_terms") or []
    match_points = structured.get("match_points") or []
    work_body = (structured.get("work_body") or structured.get("body_text") or "").strip()
    preserve_mode = structured.get("preserve_mode")
    template_mode = structured.get("template_mode") or (
        not preserve_mode and (structured.get("experiences") or structured.get("education"))
    )

    _render_match_points(story, styles, match_points, highlight_terms)

    if template_mode or (not preserve_mode and not work_body):
        _render_template_sections(story, styles, structured, highlight_terms)
    elif preserve_mode:
        summary = (structured.get("summary") or "").strip()
        if summary:
            _section_title(story, styles, "个人优势")
            story.append(Paragraph(_p(summary), styles["body"]))
            story.append(Spacer(1, 4))
        if work_body:
            _add_body_text(story, styles, work_body, highlight_terms, match_points)
    else:
        summary = (structured.get("summary") or "").strip()
        if summary:
            _section_title(story, styles, "个人优势")
            story.append(Paragraph(_apply_highlights(summary, highlight_terms), styles["body"]))
        if work_body:
            _add_body_text(story, styles, work_body, highlight_terms, match_points)

    return story


def render_resume_pdf(
    structured: dict[str, Any],
    photo_path: str | None = None,
    filename: str = "",
) -> tuple[Path, str]:
    """结构化简历 → 分页 PDF。"""
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    file_id = filename.strip() if filename else f"resume_{uuid.uuid4().hex[:8]}.pdf"
    if not file_id.lower().endswith(".pdf"):
        file_id = f"{file_id}.pdf"
    out_path = EXPORTS_DIR / file_id

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
        title=structured.get("name") or "resume",
        author="Resume Optimizer",
    )
    doc.build(_build_story(structured, photo_path))
    return out_path, _public_url("exports", file_id)


def render_text_pdf(
    resume_text: str,
    photo_path: str | None = None,
    filename: str = "",
) -> tuple[Path, str]:
    structured = text_to_structured(resume_text)
    return render_resume_pdf(structured, photo_path, filename)


def pdf_to_preview_urls(pdf_path: Path, asset_prefix: str) -> list[str]:
    import fitz

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(str(pdf_path))
    urls: list[str] = []
    for i, page in enumerate(doc):
        pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
        fname = f"{asset_prefix}_p{i + 1}.jpg"
        pix.save(str(ASSETS_DIR / fname))
        urls.append(_public_url("assets", fname))
    doc.close()
    return urls


def render_version_assets(
    structured: dict[str, Any],
    photo_path: str | None,
    export_filename: str,
) -> dict[str, Any]:
    pdf_path, pdf_url = render_resume_pdf(structured, photo_path, filename=export_filename)
    asset_prefix = Path(export_filename).stem
    preview_urls = pdf_to_preview_urls(pdf_path, asset_prefix)
    return {
        "pdf_url": pdf_url,
        "pdf_filename": export_filename,
        "preview_urls": preview_urls,
        "resume_text": structured_to_text(structured),
        "structured_json": structured,
    }


# 保留 HTML 构建供后续扩展
def build_resume_html(structured: dict[str, Any], photo_path: str | None = None) -> str:
    return structured_to_text(structured)
