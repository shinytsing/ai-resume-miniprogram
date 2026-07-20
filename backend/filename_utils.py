from __future__ import annotations

import re
from urllib.parse import unquote

# 微信 chooseMessageFile / uploadFile 临时文件名（非用户原始名）
_WECHAT_TEMP_NAME = re.compile(
    r"^[A-Za-z0-9+/=_-]{16,}$"
)


def decode_upload_filename(raw: str | None) -> str:
    """将 multipart 文件名按 UTF-8 正确解码（修复 latin-1 误读）。"""
    if not raw:
        return ""
    name = raw.strip()
    if not name:
        return ""

    # RFC 5987: filename*=UTF-8''%E9%...
    star = re.search(r"filename\*=(?:UTF-8''|utf-8'')(.+?)(?:;|$)", name, re.I)
    if star:
        try:
            return unquote(star.group(1).strip().strip('"'))
        except Exception:
            pass

    try:
        fixed = name.encode("latin-1").decode("utf-8")
        if fixed and fixed != name:
            name = fixed
    except (UnicodeDecodeError, UnicodeEncodeError):
        pass

    return name


def is_garbled_title(title: str) -> bool:
    """判断是否为微信临时名或明显乱码。"""
    if not title or not title.strip():
        return True
    t = title.strip()
    if _WECHAT_TEMP_NAME.match(t):
        return True
    # 长串且无中文，多半是临时 hash
    if len(t) > 24 and not re.search(r"[\u4e00-\u9fff]", t):
        return True
    return False


def infer_title_from_text(text: str, fallback: str = "未命名简历") -> str:
    """从简历正文前几行推断展示标题。"""
    for line in text.splitlines():
        line = line.strip()
        if not line or len(line) > 80:
            continue
        if re.search(r"[\u4e00-\u9fff]", line):
            # 去掉常见 PDF 解析噪声
            if line.startswith("（") and "上传" in line:
                continue
            return line[:100]
    return fallback


def normalize_resume_title(title: str, content: str = "") -> str:
    """对外展示/存储用的简历标题。"""
    decoded = decode_upload_filename(title)
    base = re.sub(r"\.(pdf|doc|docx|txt)$", "", decoded, flags=re.I).strip()
    if is_garbled_title(base) and content:
        inferred = infer_title_from_text(content)
        if inferred and not is_garbled_title(inferred):
            return inferred
    return base or "未命名简历"


def sanitize_filename_part(text: str, max_len: int = 32) -> str:
    """文件名安全片段（保留中文）。"""
    value = re.sub(r'[\\/:*?"<>|\r\n]+', "", (text or "").strip())
    value = re.sub(r"\s+", "", value)
    return value[:max_len] if value else ""


def build_export_filename(
    job_title: str,
    company: str = "",
    version_name: str = "",
    *,
    unique: bool = True,
) -> str:
    """
    导出 PDF 文件名，例如：测试工程师-货拉拉.pdf
    服务端存储时可带短 hash 避免重名。
    """
    import uuid

    title_part = sanitize_filename_part(job_title) or "简历"
    company_part = sanitize_filename_part(company)
    base = f"{title_part}-{company_part}" if company_part else title_part

    version_part = sanitize_filename_part(version_name, 16)
    if version_part:
        base = f"{base}-{version_part}"

    if unique:
        return f"{base}_{uuid.uuid4().hex[:8]}.pdf"
    return f"{base}.pdf"


def build_export_display_name(job_title: str, company: str = "", version_name: str = "") -> str:
    """用户可见/download 使用的文件名（无 hash）。"""
    title_part = sanitize_filename_part(job_title) or "简历"
    company_part = sanitize_filename_part(company)
    base = f"{title_part}-{company_part}" if company_part else title_part
    version_part = sanitize_filename_part(version_name, 16)
    if version_part:
        base = f"{base}-{version_part}"
    return f"{base}.pdf"

