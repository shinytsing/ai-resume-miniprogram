from __future__ import annotations

import uuid
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from config import ASSETS_DIR, EXPORTS_DIR, PUBLIC_BASE_URL


def _find_cjk_font() -> str | None:
    candidates = [
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Light.ttc",
        "/Library/Fonts/Arial Unicode.ttf",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    ]
    for path in candidates:
        if Path(path).exists():
            return path
    return None


def _register_font(c: canvas.Canvas) -> str:
    font_path = _find_cjk_font()
    if font_path:
        try:
            pdfmetrics.registerFont(TTFont("CJK", font_path, subfontIndex=0))
            return "CJK"
        except Exception:
            pass
    return "Helvetica"


def _public_url(folder: str, filename: str) -> str:
    return f"{PUBLIC_BASE_URL.rstrip('/')}/{folder}/{filename}"


def _extract_pdf_text_layout(doc) -> str:
    """按块坐标 (y, x) 排序提取，避免双栏/分页导致经历顺序错乱。"""
    parts: list[str] = []
    for page in doc:
        blocks = sorted(page.get_text("blocks"), key=lambda b: (b[1], b[0]))
        for block in blocks:
            text = (block[4] or "").strip()
            if text:
                parts.append(text)
    return "\n".join(parts).strip()


def parse_pdf(file_path: Path, asset_id: str) -> dict[str, Any]:
    """解析 PDF：提取文本、页数、头像、首页预览图。"""
    import fitz

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(str(file_path))
    page_count = len(doc)
    text = _extract_pdf_text_layout(doc)

    photo_filename = ""
    preview_urls: list[str] = []

    for i, page in enumerate(doc):
        pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
        fname = f"{asset_id}_p{i + 1}.jpg"
        pix.save(str(ASSETS_DIR / fname))
        preview_urls.append(_public_url("assets", fname))

    if page_count > 0:
        page0 = doc[0]
        best_area = 0
        best_bytes: bytes | None = None
        best_ext = "jpg"
        for img in page0.get_images(full=True):
            xref = img[0]
            try:
                base = doc.extract_image(xref)
            except Exception:
                continue
            w, h = base.get("width", 0), base.get("height", 0)
            area = w * h
            # 过滤过小图标，保留疑似证件照的大图
            if area > best_area and min(w, h) >= 40:
                best_area = area
                best_bytes = base["image"]
                best_ext = base.get("ext") or "jpg"

        if best_bytes:
            photo_filename = f"{asset_id}_photo.{best_ext}"
            (ASSETS_DIR / photo_filename).write_bytes(best_bytes)

    doc.close()

    if not text:
        text = _extract_pdf_text_fallback(file_path)

    preview_url = preview_urls[0] if preview_urls else ""
    preview_path = str(ASSETS_DIR / f"{asset_id}_p1.jpg") if preview_urls else ""

    return {
        "text": text,
        "pages": max(1, page_count),
        "photo_url": _public_url("assets", photo_filename) if photo_filename else "",
        "preview_url": preview_url,
        "preview_urls": preview_urls,
        "photo_path": str(ASSETS_DIR / photo_filename) if photo_filename else "",
        "preview_path": preview_path,
    }


def _extract_pdf_text_fallback(file_path: Path) -> str:
    from pypdf import PdfReader

    reader = PdfReader(str(file_path))
    parts = []
    for page in reader.pages:
        parts.append(page.extract_text() or "")
    return "\n".join(parts).strip()


def extract_pdf_text(file_path: Path) -> str:
    parsed = parse_pdf(file_path, uuid.uuid4().hex)
    return parsed["text"]


def export_pdf_file(
    resume_text: str,
    filename: str = "",
    photo_path: str | None = None,
    structured: dict[str, Any] | None = None,
) -> tuple[str, str]:
    from resume_template import render_resume_pdf, render_text_pdf

    if structured:
        path, url = render_resume_pdf(structured, photo_path, filename=filename)
        return url, path.name
    path, url = render_text_pdf(resume_text, photo_path, filename=filename)
    return url, path.name


def export_jpg_file(
    resume_text: str,
    filename_prefix: str = "resume",
    photo_path: str | None = None,
) -> str:
    file_id = f"{filename_prefix}_{uuid.uuid4().hex[:8]}.jpg"
    out_path = EXPORTS_DIR / file_id

    width, height = 1240, 1754
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)

    font_path = _find_cjk_font()
    try:
        font = ImageFont.truetype(font_path, 28) if font_path else ImageFont.load_default()
        title_font = ImageFont.truetype(font_path, 36) if font_path else ImageFont.load_default()
    except Exception:
        font = ImageFont.load_default()
        title_font = font

    y = 80
    if photo_path and Path(photo_path).exists():
        try:
            avatar = Image.open(photo_path).convert("RGB")
            avatar.thumbnail((180, 240))
            img.paste(avatar, (60, 60))
            y = 320
        except Exception:
            y = 80

    lines = resume_text.split("\n")
    for i, raw in enumerate(lines[:60]):
        line = raw.strip()
        if not line:
            y += 20
            continue
        f = title_font if i == 0 else font
        draw.text((60, y), line[:42], fill=(29, 29, 31), font=f)
        y += 44 if i == 0 else 36
        if y > height - 80:
            break

    img.save(out_path, "JPEG", quality=92)
    return _public_url("exports", file_id)
