from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any

from config import DB_PATH


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _month_start_iso() -> str:
    now = datetime.now(timezone.utc)
    return datetime(now.year, now.month, 1, tzinfo=timezone.utc).isoformat()


@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS resumes (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                file_path TEXT,
                pages INTEGER DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS generations (
                id TEXT PRIMARY KEY,
                resume_id TEXT NOT NULL,
                jd TEXT NOT NULL,
                job_title TEXT,
                company TEXT,
                jd_analysis TEXT,
                selected_version_id TEXT,
                exported INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (resume_id) REFERENCES resumes(id)
            );

            CREATE TABLE IF NOT EXISTS generation_versions (
                id TEXT PRIMARY KEY,
                generation_id TEXT NOT NULL,
                role_type TEXT NOT NULL,
                match_score REAL NOT NULL,
                resume_text TEXT NOT NULL,
                sort_order INTEGER DEFAULT 0,
                FOREIGN KEY (generation_id) REFERENCES generations(id)
            );

            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                openid TEXT UNIQUE NOT NULL,
                nick_name TEXT DEFAULT '',
                avatar_url TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS auth_sessions (
                token TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id)
            );
            """
        )
        _ensure_column(conn, "resumes", "user_id", "TEXT")
        _ensure_column(conn, "generations", "user_id", "TEXT")
        _ensure_column(conn, "generation_versions", "version_name", "TEXT")
        _ensure_column(conn, "generation_versions", "highlights", "TEXT")
        _ensure_column(conn, "generation_versions", "match_reason", "TEXT")
        _ensure_column(conn, "resumes", "photo_path", "TEXT")
        _ensure_column(conn, "resumes", "preview_path", "TEXT")
        _ensure_column(conn, "resumes", "photo_url", "TEXT")
        _ensure_column(conn, "resumes", "preview_url", "TEXT")
        _ensure_column(conn, "resumes", "preview_urls", "TEXT")
        _ensure_column(conn, "generation_versions", "structured_json", "TEXT")
        _ensure_column(conn, "generation_versions", "pdf_url", "TEXT")
        _ensure_column(conn, "generation_versions", "preview_urls", "TEXT")


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, col_type: str) -> None:
    cols = {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}")


def get_or_create_user(openid: str) -> dict[str, Any]:
    now = _now_iso()
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE openid = ?", (openid,)).fetchone()
        if row:
            return dict(row)
        user_id = str(uuid.uuid4())
        conn.execute(
            """
            INSERT INTO users (id, openid, nick_name, avatar_url, created_at, updated_at)
            VALUES (?, ?, '', '', ?, ?)
            """,
            (user_id, openid, now, now),
        )
        return dict(conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone())


def create_session(user_id: str, token: str, expires_at: str) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO auth_sessions (token, user_id, expires_at, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (token, user_id, expires_at, _now_iso()),
        )


def get_user_by_token(token: str) -> dict[str, Any] | None:
    if not token:
        return None
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT u.* FROM users u
            JOIN auth_sessions s ON s.user_id = u.id
            WHERE s.token = ? AND s.expires_at > ?
            """,
            (token, _now_iso()),
        ).fetchone()
        return dict(row) if row else None


def update_user_profile(user_id: str, nick_name: str | None = None, avatar_url: str | None = None) -> dict[str, Any]:
    now = _now_iso()
    with get_conn() as conn:
        if nick_name is not None:
            conn.execute("UPDATE users SET nick_name = ?, updated_at = ? WHERE id = ?", (nick_name, now, user_id))
        if avatar_url is not None:
            conn.execute("UPDATE users SET avatar_url = ?, updated_at = ? WHERE id = ?", (avatar_url, now, user_id))
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row)


def list_resumes(user_id: str | None = None) -> list[dict[str, Any]]:
    with get_conn() as conn:
        if user_id:
            rows = conn.execute(
                "SELECT * FROM resumes WHERE user_id = ? ORDER BY updated_at DESC",
                (user_id,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM resumes ORDER BY updated_at DESC").fetchall()
        return [_parse_resume_row(r) for r in rows]


def _parse_resume_row(row: sqlite3.Row | dict) -> dict[str, Any]:
    data = dict(row)
    try:
        data["preview_urls"] = json.loads(data.get("preview_urls") or "[]")
    except json.JSONDecodeError:
        data["preview_urls"] = []
    if not data["preview_urls"] and data.get("preview_url"):
        data["preview_urls"] = [data["preview_url"]]
    return data


def get_resume(resume_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM resumes WHERE id = ?", (resume_id,)).fetchone()
        return _parse_resume_row(row) if row else None


def create_resume(
    title: str,
    content: str,
    file_path: str | None = None,
    pages: int = 1,
    user_id: str | None = None,
    photo_path: str | None = None,
    preview_path: str | None = None,
    photo_url: str | None = None,
    preview_url: str | None = None,
    preview_urls: list[str] | None = None,
) -> dict[str, Any]:
    resume_id = str(uuid.uuid4())
    now = _now_iso()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO resumes (
                id, title, content, file_path, pages, user_id,
                photo_path, preview_path, photo_url, preview_url, preview_urls,
                created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                resume_id,
                title,
                content,
                file_path,
                pages,
                user_id,
                photo_path,
                preview_path,
                photo_url,
                preview_url,
                json.dumps(preview_urls or [], ensure_ascii=False),
                now,
                now,
            ),
        )
    return get_resume(resume_id)  # type: ignore


def delete_resume(resume_id: str) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM resumes WHERE id = ?", (resume_id,))
        return cur.rowcount > 0


def update_resume(
    resume_id: str,
    title: str | None = None,
    content: str | None = None,
) -> dict[str, Any] | None:
    now = _now_iso()
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM resumes WHERE id = ?", (resume_id,)).fetchone()
        if not row:
            return None
        new_title = title if title is not None else row["title"]
        new_content = content if content is not None else row["content"]
        conn.execute(
            """
            UPDATE resumes SET title = ?, content = ?, updated_at = ? WHERE id = ?
            """,
            (new_title, new_content, now, resume_id),
        )
    return get_resume(resume_id)


def update_resume_previews(
    resume_id: str,
    preview_urls: list[str],
    preview_url: str | None = None,
) -> dict[str, Any] | None:
    now = _now_iso()
    with get_conn() as conn:
        if not conn.execute("SELECT 1 FROM resumes WHERE id = ?", (resume_id,)).fetchone():
            return None
        conn.execute(
            """
            UPDATE resumes
            SET preview_urls = ?, preview_url = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                json.dumps(preview_urls, ensure_ascii=False),
                preview_url or (preview_urls[0] if preview_urls else ""),
                now,
                resume_id,
            ),
        )
    return get_resume(resume_id)


def save_generation(
    resume_id: str,
    jd: str,
    job_title: str,
    company: str,
    jd_analysis: dict,
    versions: list[dict],
    user_id: str | None = None,
) -> dict[str, Any]:
    generation_id = str(uuid.uuid4())
    now = _now_iso()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO generations (id, resume_id, jd, job_title, company, jd_analysis, user_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                generation_id,
                resume_id,
                jd,
                job_title,
                company,
                json.dumps(jd_analysis, ensure_ascii=False),
                user_id,
                now,
            ),
        )
        for idx, ver in enumerate(versions):
            version_id = ver.get("version_id") or str(uuid.uuid4())
            ver["version_id"] = version_id
            conn.execute(
                """
                INSERT INTO generation_versions
                (id, generation_id, role_type, match_score, resume_text, sort_order,
                 version_name, highlights, match_reason, structured_json, pdf_url, preview_urls)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    version_id,
                    generation_id,
                    ver["role_type"],
                    ver["match_score"],
                    ver["resume"],
                    idx,
                    ver.get("version_name") or "",
                    json.dumps(ver.get("highlights") or [], ensure_ascii=False),
                    ver.get("match_reason") or "",
                    json.dumps(ver.get("structured") or {}, ensure_ascii=False),
                    ver.get("pdf_url") or "",
                    json.dumps(ver.get("preview_urls") or [], ensure_ascii=False),
                ),
            )
    return get_generation(generation_id)  # type: ignore


def get_generation(generation_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        gen = conn.execute("SELECT * FROM generations WHERE id = ?", (generation_id,)).fetchone()
        if not gen:
            return None
        versions = conn.execute(
            """
            SELECT id AS version_id, role_type, match_score, resume_text AS resume,
                   sort_order, version_name, highlights, match_reason,
                   structured_json, pdf_url, preview_urls
            FROM generation_versions
            WHERE generation_id = ?
            ORDER BY sort_order ASC
            """,
            (generation_id,),
        ).fetchall()
        result = dict(gen)
        result["jd_analysis"] = json.loads(result.get("jd_analysis") or "{}")
        parsed_versions = []
        for v in versions:
            row = dict(v)
            try:
                row["highlights"] = json.loads(row.get("highlights") or "[]")
            except json.JSONDecodeError:
                row["highlights"] = []
            try:
                row["structured"] = json.loads(row.get("structured_json") or "{}")
            except json.JSONDecodeError:
                row["structured"] = {}
            try:
                row["preview_urls"] = json.loads(row.get("preview_urls") or "[]")
            except json.JSONDecodeError:
                row["preview_urls"] = []
            parsed_versions.append(row)
        result["versions"] = parsed_versions
        return result


def list_generations(user_id: str | None = None) -> list[dict[str, Any]]:
    with get_conn() as conn:
        if user_id:
            rows = conn.execute(
                """
                SELECT * FROM generations
                WHERE user_id = ?
                ORDER BY created_at DESC LIMIT 50
                """,
                (user_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM generations ORDER BY created_at DESC LIMIT 50"
            ).fetchall()
        items = []
        for row in rows:
            gen = dict(row)
            versions = conn.execute(
                """
                SELECT id AS version_id, role_type, match_score, resume_text AS resume,
                       sort_order, version_name, highlights, match_reason,
                       structured_json, pdf_url, preview_urls
                FROM generation_versions WHERE generation_id = ? ORDER BY sort_order
                """,
                (gen["id"],),
            ).fetchall()
            gen["versions"] = []
            for v in versions:
                row = dict(v)
                try:
                    row["highlights"] = json.loads(row.get("highlights") or "[]")
                except json.JSONDecodeError:
                    row["highlights"] = []
                try:
                    row["structured"] = json.loads(row.get("structured_json") or "{}")
                except json.JSONDecodeError:
                    row["structured"] = {}
                try:
                    row["preview_urls"] = json.loads(row.get("preview_urls") or "[]")
                except json.JSONDecodeError:
                    row["preview_urls"] = []
                gen["versions"].append(row)
            gen["score"] = max((v["match_score"] for v in gen["versions"]), default=0)
            items.append(gen)
        return items


def update_generation_version(
    generation_id: str,
    version_id: str,
    resume_text: str,
    structured: dict[str, Any],
    pdf_url: str,
    preview_urls: list[str],
) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id FROM generation_versions WHERE generation_id = ? AND id = ?",
            (generation_id, version_id),
        ).fetchone()
        if not row:
            return None
        conn.execute(
            """
            UPDATE generation_versions
            SET resume_text = ?, structured_json = ?, pdf_url = ?, preview_urls = ?
            WHERE generation_id = ? AND id = ?
            """,
            (
                resume_text,
                json.dumps(structured, ensure_ascii=False),
                pdf_url,
                json.dumps(preview_urls, ensure_ascii=False),
                generation_id,
                version_id,
            ),
        )
    return get_generation(generation_id)


def mark_exported(generation_id: str | None, version_id: str | None) -> None:
    if not generation_id:
        return
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE generations
            SET exported = 1, selected_version_id = COALESCE(?, selected_version_id)
            WHERE id = ?
            """,
            (version_id, generation_id),
        )


def get_user_stats(user_id: str | None = None) -> dict[str, int]:
    with get_conn() as conn:
        if user_id:
            resume_versions = conn.execute(
                "SELECT COUNT(*) AS c FROM resumes WHERE user_id = ?",
                (user_id,),
            ).fetchone()["c"]
            monthly_generated = conn.execute(
                """
                SELECT COUNT(*) AS c FROM generations
                WHERE created_at >= ? AND user_id = ?
                """,
                (_month_start_iso(), user_id),
            ).fetchone()["c"]
            exported = conn.execute(
                """
                SELECT COUNT(*) AS c FROM generations
                WHERE exported = 1 AND user_id = ?
                """,
                (user_id,),
            ).fetchone()["c"]
        else:
            resume_versions = conn.execute("SELECT COUNT(*) AS c FROM resumes").fetchone()["c"]
            monthly_generated = conn.execute(
                "SELECT COUNT(*) AS c FROM generations WHERE created_at >= ?",
                (_month_start_iso(),),
            ).fetchone()["c"]
            exported = conn.execute(
                "SELECT COUNT(*) AS c FROM generations WHERE exported = 1"
            ).fetchone()["c"]
        return {
            "resume_versions": resume_versions,
            "monthly_generated": monthly_generated,
            "exported": exported,
        }
