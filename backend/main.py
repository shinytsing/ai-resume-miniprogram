from __future__ import annotations

import re
import uuid
from pathlib import Path
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import database as db
from config import ASSETS_DIR, EXPORTS_DIR, PUBLIC_BASE_URL, UPLOADS_DIR
from deepseek_client import DeepSeekError, analyze_jd, generate_resume_versions
from export_service import export_jpg_file, export_pdf_file, parse_pdf
from filename_utils import (
    build_export_display_name,
    build_export_filename,
    decode_upload_filename,
    infer_title_from_text,
    is_garbled_title,
    normalize_resume_title,
)
from resume_preserve import merge_preserved_version, parse_resume_preserve
from resume_template import render_version_assets
from wechat_auth import WeChatAuthError, code_to_session, new_token

# ensure dirs via config import side effects
from config import DATA_DIR  # noqa: F401

app = FastAPI(title="Resume Optimization API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/exports", StaticFiles(directory=str(EXPORTS_DIR)), name="exports")
app.mount("/uploads", StaticFiles(directory=str(UPLOADS_DIR)), name="uploads")
app.mount("/assets", StaticFiles(directory=str(ASSETS_DIR)), name="assets")


@app.on_event("startup")
def startup() -> None:
    db.init_db()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


class GenerateRequest(BaseModel):
    jd: str = Field(..., min_length=10)
    resume_id: str


class ExportRequest(BaseModel):
    resume_id: Optional[str] = None
    role_type: Optional[str] = None
    resume: Optional[str] = None
    generation_id: Optional[str] = None
    version_id: Optional[str] = None
    force: bool = False


class VersionUpdateRequest(BaseModel):
    resume: str = Field(..., min_length=10)


class AnalyzeRequest(BaseModel):
    jd: str = Field(..., min_length=10)


class LoginRequest(BaseModel):
    code: str = Field(..., min_length=4)


class ProfileUpdateRequest(BaseModel):
    nick_name: Optional[str] = None
    avatar_url: Optional[str] = None


class ResumeUpdateRequest(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=100)
    content: Optional[str] = Field(None, min_length=10)


def _token_from_header(authorization: Optional[str] = Header(None)) -> Optional[str]:
    if not authorization:
        return None
    if authorization.startswith("Bearer "):
        return authorization[7:].strip()
    return authorization.strip()


def _current_user(authorization: Optional[str] = Header(None)) -> Optional[dict[str, Any]]:
    token = _token_from_header(authorization)
    if not token:
        return None
    return db.get_user_by_token(token)


def _user_payload(user: dict[str, Any]) -> dict[str, Any]:
    openid = user.get("openid") or ""
    return {
        "nick_name": user.get("nick_name") or "",
        "avatar_url": user.get("avatar_url") or "",
        "wechat_id": f"wx_{openid[-8:]}" if openid else "",
        "is_member": True,
        "is_authorized": bool(user.get("nick_name")),
    }


@app.post("/api/auth/login")
async def login_api(body: LoginRequest) -> dict[str, Any]:
    try:
        session = await code_to_session(body.code)
    except WeChatAuthError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    user = db.get_or_create_user(session["openid"])
    token = new_token()
    expires_at = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    db.create_session(user["id"], token, expires_at)

    return {
        "token": token,
        "user": _user_payload(user),
        "dev_mode": session.get("dev_mode", False),
    }


@app.get("/api/auth/me")
def me_api(authorization: Optional[str] = Header(None)) -> dict[str, Any]:
    user = _current_user(authorization)
    if not user:
        raise HTTPException(status_code=401, detail="未登录")
    return {"user": _user_payload(user)}


@app.post("/api/auth/profile")
def update_profile_api(
    body: ProfileUpdateRequest,
    authorization: Optional[str] = Header(None),
) -> dict[str, Any]:
    user = _current_user(authorization)
    if not user:
        raise HTTPException(status_code=401, detail="未登录")
    updated = db.update_user_profile(user["id"], body.nick_name, body.avatar_url)
    return {"user": _user_payload(updated)}


def _file_url(row: dict) -> str:
    fp = row.get("file_path")
    if not fp:
        return ""
    return f"{PUBLIC_BASE_URL.rstrip('/')}/uploads/{Path(fp).name}"


def _resume_item(row: dict) -> dict[str, Any]:
    preview_urls = row.get("preview_urls") or []
    if not preview_urls and row.get("preview_url"):
        preview_urls = [row["preview_url"]]
    display_title = normalize_resume_title(row.get("title") or "", row.get("content") or "")
    return {
        "resume_id": row["id"],
        "id": row["id"],
        "title": display_title,
        "updated_at": row["updated_at"],
        "pages": row["pages"],
        "photo_url": row.get("photo_url") or "",
        "preview_url": row.get("preview_url") or (preview_urls[0] if preview_urls else ""),
        "preview_urls": preview_urls,
        "file_url": _file_url(row),
    }


def _ensure_resume_previews(row: dict) -> dict:
    """旧数据仅有一页预览时，从原 PDF 重新生成全部预览页。"""
    pages = int(row.get("pages") or 1)
    urls = row.get("preview_urls") or []
    if len(urls) >= pages:
        return row
    fp = row.get("file_path")
    if not fp:
        return row
    path = Path(fp)
    if not path.exists() or path.suffix.lower() != ".pdf":
        return row
    try:
        parsed = parse_pdf(path, path.stem)
        updated = db.update_resume_previews(
            row["id"],
            parsed.get("preview_urls") or [],
            parsed.get("preview_url") or "",
        )
        return updated or row
    except Exception:
        return row


def _generation_to_history(gen: dict) -> dict[str, Any]:
    versions = []
    for v in gen.get("versions", []):
        name = v.get("version_name") or _role_name(v.get("role_type", ""))
        versions.append(
            {
                "id": v["version_id"],
                "version_id": v["version_id"],
                "role_type": v["role_type"],
                "name": name,
                "score": v["match_score"],
                "match_score": v["match_score"],
                "match_reason": v.get("match_reason") or "",
                "highlights": v.get("highlights") or [],
                "resume": v["resume"],
                "pdf_url": v.get("pdf_url") or "",
                "preview_urls": v.get("preview_urls") or [],
            }
        )
    top = max((v["match_score"] for v in versions), default=0)
    return {
        "id": gen["id"],
        "history_id": gen["id"],
        "job_title": gen.get("job_title") or "目标岗位",
        "company": _normalize_company(gen.get("company")),
        "created_at": gen["created_at"],
        "date": gen["created_at"],
        "score": top,
        "versions": versions,
        "jd": gen.get("jd"),
        "selected_version_id": gen.get("selected_version_id"),
    }


def _role_name(role_type: str) -> str:
    return {"product": "产品方向", "ops": "运营方向", "data": "数据方向"}.get(role_type, role_type)


def _normalize_company(company: str | None) -> str:
    value = (company or "").strip()
    if value in {"", "未知", "公司或未知", "未知公司", "目标公司", "未提及", "无"}:
        return ""
    return value


@app.get("/api/resumes")
def list_resumes_api(authorization: Optional[str] = Header(None)) -> dict[str, Any]:
    user = _current_user(authorization)
    user_id = user["id"] if user else None
    items = [_resume_item(r) for r in db.list_resumes(user_id)]
    return {"items": items}


@app.get("/api/resumes/{resume_id}")
def get_resume_api(resume_id: str) -> dict[str, Any]:
    row = db.get_resume(resume_id)
    if not row:
        raise HTTPException(status_code=404, detail="简历不存在")
    row = _ensure_resume_previews(row)
    item = _resume_item(row)
    item["content"] = row["content"]
    return {"item": item}


@app.put("/api/resumes/{resume_id}")
def update_resume_api(resume_id: str, body: ResumeUpdateRequest) -> dict[str, Any]:
    if body.title is None and body.content is None:
        raise HTTPException(status_code=400, detail="请提供要更新的字段")
    updated = db.update_resume(resume_id, body.title, body.content)
    if not updated:
        raise HTTPException(status_code=404, detail="简历不存在")
    item = _resume_item(updated)
    item["content"] = updated["content"]
    return {"item": item}


@app.delete("/api/resumes/{resume_id}")
def delete_resume_api(resume_id: str) -> dict[str, bool]:
    ok = db.delete_resume(resume_id)
    if not ok:
        raise HTTPException(status_code=404, detail="简历不存在")
    return {"ok": True}


@app.post("/api/resume/upload")
async def upload_resume_api(
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    authorization: Optional[str] = Header(None),
) -> dict[str, Any]:
    suffix = Path(file.filename or "resume.pdf").suffix.lower()
    if suffix not in {".pdf", ".doc", ".docx", ".txt"}:
        raise HTTPException(status_code=400, detail="仅支持 PDF/DOC/DOCX/TXT")

    file_id = f"{uuid.uuid4().hex}{suffix}"
    dest = UPLOADS_DIR / file_id
    content_bytes = await file.read()
    dest.write_bytes(content_bytes)

    raw_name = decode_upload_filename(title or file.filename or "未命名简历")
    resume_title = re.sub(r"\.(pdf|doc|docx|txt)$", "", raw_name, flags=re.I).strip() or "未命名简历"
    text = ""
    pages = 1
    photo_path = ""
    preview_path = ""
    photo_url = ""
    preview_url = ""
    preview_urls: list[str] = []

    if suffix == ".pdf":
        try:
            asset_id = Path(file_id).stem
            parsed = parse_pdf(dest, asset_id)
            text = parsed["text"]
            pages = parsed["pages"]
            photo_path = parsed.get("photo_path") or ""
            preview_path = parsed.get("preview_path") or ""
            photo_url = parsed.get("photo_url") or ""
            preview_url = parsed.get("preview_url") or ""
            preview_urls = parsed.get("preview_urls") or []
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"PDF 解析失败: {exc}") from exc
    elif suffix == ".txt":
        text = content_bytes.decode("utf-8", errors="ignore")
    else:
        text = f"（已上传文件 {raw_name}，请在后续版本中完善 DOC 解析）\n" + resume_title

    if not text.strip():
        text = resume_title

    if is_garbled_title(resume_title) and text:
        resume_title = infer_title_from_text(text, resume_title)

    user = _current_user(authorization)
    user_id = user["id"] if user else None

    row = db.create_resume(
        title=resume_title,
        content=text,
        file_path=str(dest),
        pages=pages,
        user_id=user_id,
        photo_path=photo_path or None,
        preview_path=preview_path or None,
        photo_url=photo_url or None,
        preview_url=preview_url or None,
        preview_urls=preview_urls or None,
    )
    return {
        "resume_id": row["id"],
        "title": normalize_resume_title(row["title"], text),
        "pages": row["pages"],
        "photo_url": photo_url,
        "preview_url": preview_url,
        "preview_urls": preview_urls,
        "file_url": _file_url(row),
    }


@app.post("/api/jd/analyze")
async def analyze_jd_api(body: AnalyzeRequest) -> dict[str, Any]:
    try:
        analysis = await analyze_jd(body.jd)
        return analysis
    except DeepSeekError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


def _ensure_fresh_resume_content(resume: dict[str, Any]) -> dict[str, Any]:
    """若存在 PDF 原件，用布局感知解析刷新正文（修复经历顺序错乱）。"""
    file_path = resume.get("file_path") or ""
    path = Path(file_path) if file_path else None
    if not path or not path.exists() or path.suffix.lower() != ".pdf":
        return resume
    try:
        parsed = parse_pdf(path, path.stem)
        fresh = (parsed.get("text") or "").strip()
        if fresh and fresh != (resume.get("content") or "").strip():
            updated = db.update_resume(resume["id"], content=fresh)
            return updated or resume
    except Exception:
        pass
    return resume


@app.post("/api/resume/generate")
async def generate_resume_api(
    body: GenerateRequest,
    authorization: Optional[str] = Header(None),
) -> dict[str, Any]:
    resume = db.get_resume(body.resume_id)
    if not resume:
        raise HTTPException(status_code=404, detail="简历不存在")

    resume = _ensure_fresh_resume_content(resume)

    try:
        jd_analysis = await analyze_jd(body.jd)
        versions, gap_analysis = await generate_resume_versions(body.jd, resume["content"], jd_analysis)
    except DeepSeekError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    photo_path = resume.get("photo_path") or ""
    rendered_versions: list[dict] = []
    job_title = jd_analysis.get("job_title") or "目标岗位"
    company = _normalize_company(jd_analysis.get("company"))

    for v in versions:
        structured = v.get("structured") or {}
        storage_name = build_export_filename(job_title, company, v.get("version_name") or "")
        try:
            assets = render_version_assets(structured, photo_path or None, storage_name)
            v["resume"] = assets["resume_text"]
            v["pdf_url"] = assets["pdf_url"]
            v["pdf_filename"] = assets.get("pdf_filename") or storage_name
            v["pdf_display_name"] = build_export_display_name(job_title, company, v.get("version_name") or "")
            v["preview_urls"] = assets["preview_urls"]
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"简历 PDF 渲染失败: {exc}") from exc
        rendered_versions.append(v)

    user = _current_user(authorization)
    user_id = user["id"] if user else None

    saved = db.save_generation(
        resume_id=body.resume_id,
        jd=body.jd,
        job_title=job_title,
        company=company,
        jd_analysis=jd_analysis,
        versions=rendered_versions,
        user_id=user_id,
    )

    response_versions = []
    for v in saved["versions"]:
        response_versions.append(
            {
                "version_id": v["version_id"],
                "role_type": v["role_type"],
                "version_name": v.get("version_name") or "",
                "match_score": v["match_score"],
                "match_reason": v.get("match_reason") or "",
                "highlights": v.get("highlights") or [],
                "resume": v["resume"],
                "pdf_url": v.get("pdf_url") or "",
                "pdf_filename": v.get("pdf_filename") or "",
                "pdf_display_name": build_export_display_name(
                    job_title, company, v.get("version_name") or ""
                ),
                "preview_urls": v.get("preview_urls") or [],
            }
        )

    top_pdf = response_versions[0]["pdf_url"] if response_versions else ""
    return {
        "generation_id": saved["id"],
        "id": saved["id"],
        "job_title": job_title,
        "company": company,
        "versions": response_versions,
        "pdf_url": top_pdf,
        "jpg_url": "",
        "jd_analysis": jd_analysis,
        "gap_analysis": gap_analysis,
    }


@app.get("/api/history")
def list_history_api(authorization: Optional[str] = Header(None)) -> dict[str, Any]:
    user = _current_user(authorization)
    user_id = user["id"] if user else None
    items = [_generation_to_history(g) for g in db.list_generations(user_id)]
    return {"items": items}


def _merge_edited_structured(old: dict[str, Any], resume_text: str) -> dict[str, Any]:
    preserved = parse_resume_preserve(resume_text)
    llm_stub = {
        "match_points": (old or {}).get("match_points") or [],
        "highlight_terms": (old or {}).get("highlight_terms") or [],
        "name": (old or {}).get("name") or "",
        "contact_line": (old or {}).get("contact_line") or "",
        "job_intent": (old or {}).get("job_intent") or "",
        "years_exp": (old or {}).get("years_exp") or "",
    }
    return merge_preserved_version(preserved, llm_stub)


@app.put("/api/generations/{generation_id}/versions/{version_id}")
def update_generation_version_api(
    generation_id: str,
    version_id: str,
    body: VersionUpdateRequest,
) -> dict[str, Any]:
    gen = db.get_generation(generation_id)
    if not gen:
        raise HTTPException(status_code=404, detail="记录不存在")

    version = next((v for v in gen["versions"] if v["version_id"] == version_id), None)
    if not version:
        raise HTTPException(status_code=404, detail="版本不存在")

    resume_text = body.resume.strip()
    structured = _merge_edited_structured(version.get("structured") or {}, resume_text)

    resume_row = db.get_resume(gen.get("resume_id") or "")
    photo_path = (resume_row or {}).get("photo_path") or ""
    if photo_path and not Path(photo_path).exists():
        photo_path = ""

    job_title = gen.get("job_title") or "目标岗位"
    company = _normalize_company(gen.get("company"))
    version_name = version.get("version_name") or ""
    pdf_url = version.get("pdf_url") or ""
    storage_name = Path(pdf_url.split("/")[-1]).name if pdf_url else ""
    if not storage_name.lower().endswith(".pdf"):
        storage_name = build_export_filename(job_title, company, version_name)

    try:
        assets = render_version_assets(structured, photo_path or None, storage_name)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"简历 PDF 渲染失败: {exc}") from exc

    updated = db.update_generation_version(
        generation_id,
        version_id,
        assets["resume_text"],
        assets["structured_json"],
        assets["pdf_url"],
        assets["preview_urls"],
    )
    if not updated:
        raise HTTPException(status_code=404, detail="更新失败")

    new_ver = next((v for v in updated["versions"] if v["version_id"] == version_id), None)
    display_name = build_export_display_name(job_title, company, version_name)
    return {
        "generation_id": generation_id,
        "version_id": version_id,
        "resume": assets["resume_text"],
        "pdf_url": assets["pdf_url"],
        "pdf_display_name": display_name,
        "preview_urls": assets["preview_urls"],
        "match_score": (new_ver or version).get("match_score") or 0,
    }


@app.get("/api/history/{history_id}")
def get_history_api(history_id: str) -> dict[str, Any]:
    gen = db.get_generation(history_id)
    if not gen:
        raise HTTPException(status_code=404, detail="记录不存在")
    item = _generation_to_history(gen)
    exports = []
    if gen.get("exported") and gen.get("selected_version_id"):
        ver = next((v for v in item["versions"] if v["id"] == gen["selected_version_id"]), None)
        if ver:
            exports.append(
                {
                    "id": ver["id"],
                    "name": ver["name"],
                    "format": "PDF",
                    "date": gen["created_at"],
                }
            )
    return {"item": item, "exports": exports}


@app.get("/api/user/stats")
def user_stats_api(authorization: Optional[str] = Header(None)) -> dict[str, int]:
    user = _current_user(authorization)
    user_id = user["id"] if user else None
    return db.get_user_stats(user_id)


def _resolve_resume_text(body: ExportRequest) -> str:
    if body.resume and body.resume.strip():
        return body.resume.strip()

    if body.generation_id and body.version_id:
        gen = db.get_generation(body.generation_id)
        if gen:
            for v in gen["versions"]:
                if v["version_id"] == body.version_id:
                    return v["resume"]

    if body.resume_id:
        row = db.get_resume(body.resume_id)
        if row:
            return row["content"]

    raise HTTPException(status_code=400, detail="缺少可导出的简历内容")


def _resolve_photo_path(body: ExportRequest) -> str | None:
    resume_id = body.resume_id
    if not resume_id and body.generation_id:
        gen = db.get_generation(body.generation_id)
        if gen:
            resume_id = gen.get("resume_id")
    if not resume_id:
        return None
    row = db.get_resume(resume_id)
    if not row:
        return None
    path = row.get("photo_path") or ""
    return path if path and Path(path).exists() else None


def _resolve_structured(body: ExportRequest) -> dict[str, Any] | None:
    if body.generation_id and body.version_id:
        gen = db.get_generation(body.generation_id)
        if gen:
            for v in gen["versions"]:
                if v["version_id"] == body.version_id:
                    structured = v.get("structured") or {}
                    if structured:
                        return structured
    return None


def _resolve_version_pdf(body: ExportRequest) -> str | None:
    if body.generation_id and body.version_id:
        gen = db.get_generation(body.generation_id)
        if gen:
            for v in gen["versions"]:
                if v["version_id"] == body.version_id and v.get("pdf_url"):
                    return v["pdf_url"]
    return None


def _export_names_for_version(gen: dict[str, Any], version: dict[str, Any]) -> tuple[str, str]:
    job_title = gen.get("job_title") or "目标岗位"
    company = _normalize_company(gen.get("company"))
    version_name = version.get("version_name") or version.get("name") or ""
    display = build_export_display_name(job_title, company, version_name)
    storage = version.get("pdf_filename") or ""
    if not storage and version.get("pdf_url"):
        storage = Path(version["pdf_url"].split("/")[-1]).name
    return display, storage


@app.post("/api/export/pdf")
def export_pdf_api(body: ExportRequest) -> dict[str, str]:
    gen = db.get_generation(body.generation_id) if body.generation_id else None
    version = None
    if gen and body.version_id:
        version = next((v for v in gen["versions"] if v["version_id"] == body.version_id), None)

    existing = None if body.force else _resolve_version_pdf(body)
    if existing:
        db.mark_exported(body.generation_id, body.version_id)
        display, storage = _export_names_for_version(gen, version or {}) if gen else ("resume.pdf", "")
        return {
            "url": existing,
            "pdf_url": existing,
            "filename": storage or display,
            "display_name": display,
        }

    text = _resolve_resume_text(body)
    photo_path = _resolve_photo_path(body)
    structured = _resolve_structured(body)
    display = build_export_display_name(
        (gen or {}).get("job_title") or "目标岗位",
        _normalize_company((gen or {}).get("company")),
        (version or {}).get("version_name") or "",
    )
    storage = build_export_filename(
        (gen or {}).get("job_title") or "目标岗位",
        _normalize_company((gen or {}).get("company")),
        (version or {}).get("version_name") or "",
    )
    url, saved_name = export_pdf_file(text, filename=storage, photo_path=photo_path, structured=structured)
    db.mark_exported(body.generation_id, body.version_id)
    return {
        "url": url,
        "pdf_url": url,
        "filename": saved_name,
        "display_name": display,
    }


@app.post("/api/export/jpg")
def export_jpg_api(body: ExportRequest) -> dict[str, str]:
    text = _resolve_resume_text(body)
    photo_path = _resolve_photo_path(body)
    url = export_jpg_file(text, photo_path=photo_path)
    db.mark_exported(body.generation_id, body.version_id)
    return {"url": url, "jpg_url": url}


if __name__ == "__main__":
    import uvicorn

    from config import HOST, PORT

    uvicorn.run("main:app", host=HOST, port=PORT, reload=True)
