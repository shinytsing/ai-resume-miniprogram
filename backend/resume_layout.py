from __future__ import annotations

import re

SECTION_MARKERS = {"个人优势", "工作经历", "项目经历", "教育经历", "专业技能"}

_BULLET_PREFIX = re.compile(r"^[●•\-★·*]")
_NUMBER_PREFIX = re.compile(r"^\d+[.、)]")
_PERIOD_PATTERN = re.compile(r"\d{4}[.\-/年]")
_ORG_PATTERN = re.compile(r"(公司|集团|科技|网络|有限|股份|大学|学院|学校)")


def is_bullet_line(line: str) -> bool:
    s = (line or "").strip()
    return bool(_BULLET_PREFIX.match(s) or _NUMBER_PREFIX.match(s))


def looks_like_period(line: str) -> bool:
    return bool(_PERIOD_PATTERN.search(line or ""))


def looks_like_org(line: str, section: str = "") -> bool:
    s = (line or "").strip()
    if not s:
        return False
    if section == "教育经历":
        return bool(re.search(r"(大学|学院|学校|中学)", s))
    return bool(_ORG_PATTERN.search(s))


def try_parse_entry(lines: list[str], index: int, section: str) -> tuple[str, str, str, int] | None:
    if index >= len(lines):
        return None
    l0 = lines[index].strip()
    if not l0 or l0 in SECTION_MARKERS or is_bullet_line(l0):
        return None

    if section == "教育经历":
        # 单行：湖北汽车工业学院本科计算机科学与技术2018-2022
        one = re.match(
            r"^(.+?(?:大学|学院|学校|中学))\s*(本科|硕士|博士|专科|研究生)?\s*(.*?)\s*(\d{4}(?:[.\-/年]\d{1,2})?[.\-/至到—–]+\d{2,4}|至今).*$",
            l0,
        )
        if one:
            school, degree, major, period = one.group(1), one.group(2) or "", one.group(3) or "", one.group(4)
            role = " · ".join(x for x in [degree.strip(), major.strip()] if x)
            return school.strip(), role, period.strip(), index + 1

        if index + 3 < len(lines):
            l1, l2, l3 = lines[index + 1].strip(), lines[index + 2].strip(), lines[index + 3].strip()
            if looks_like_period(l3) and looks_like_org(l0, section):
                role = f"{l1} · {l2}".strip(" ·") if l2 else l1
                return l0, role, l3, index + 4

        if index + 2 < len(lines):
            l1, l2 = lines[index + 1].strip(), lines[index + 2].strip()
            if looks_like_period(l2) and looks_like_org(l0, section):
                return l0, l1, l2, index + 3

    if index + 2 < len(lines):
        l1, l2 = lines[index + 1].strip(), lines[index + 2].strip()
        if looks_like_period(l2) and (looks_like_org(l0, section) or len(l0) >= 6):
            if l0 not in {"内容:", "业绩:", "具体工作内容："}:
                return l0, l1, l2, index + 3

    return None


def _infer_section(lines: list[str], index: int) -> str:
    section = ""
    for j in range(index):
        s = lines[j].strip()
        if s in SECTION_MARKERS:
            section = s
    return section


def is_header_meta_line(line: str) -> bool:
    s = (line or "").strip()
    if not s:
        return True
    if "求职意向" in s or ("年" in s and "经验" in s):
        return True
    if re.search(r"\d{7,}", s) or "@" in s:
        return True
    if re.fullmatch(r"[\u4e00-\u9fff·]{2,6}", s):
        return True
    if "|" in s and ("岁" in s or "男" in s or "女" in s):
        return True
    return False


def is_structural_line(line: str, lines: list[str], index: int, section: str = "") -> bool:
    s = (line or "").strip()
    if not s:
        return True
    if s in SECTION_MARKERS:
        return True
    if s in {"内容:", "业绩:", "具体工作内容："}:
        return True
    if is_bullet_line(s):
        return True
    if not section and is_header_meta_line(s):
        return True
    if try_parse_entry(lines, index, section):
        return True
    return False


def normalize_resume_text(text: str) -> str:
    """合并 PDF 软换行，保持章节/经历条目边界。"""
    lines = [ln.strip() for ln in text.splitlines()]
    merged: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line:
            merged.append("")
            i += 1
            continue

        section = _infer_section(lines, i)
        if is_structural_line(line, lines, i, section):
            merged.append(line)
            i += 1
            continue

        buf = line
        i += 1
        while i < len(lines):
            nxt = lines[i]
            if not nxt:
                break
            section = _infer_section(lines, i)
            if is_structural_line(nxt, lines, i, section):
                break
            buf += nxt
            i += 1
        merged.append(buf)

    return "\n".join(merged)


_SKIP_LABELS = {"内容:", "业绩:", "具体工作内容：", "具体工作内容:"}


def _clean_bullet(line: str) -> str:
    s = (line or "").strip()
    s = re.sub(r"^[●•\-★·*]+\s*", "", s)
    s = re.sub(r"^\d+[.、)]\s*", "", s)
    return s.strip()


def parse_sections_structured(text: str) -> dict:
    """把正文解析为固定模版可用的结构化字段。"""
    text = normalize_resume_text(text or "")
    lines = [ln.strip() for ln in text.splitlines()]

    experiences: list[dict] = []
    projects: list[dict] = []
    education: list[dict] = []
    skills: list[str] = []
    section = ""
    current: dict | None = None
    bullets: list[str] = []

    def flush_current() -> None:
        nonlocal current, bullets
        if not current:
            bullets = []
            return
        current["bullets"] = [b for b in bullets if b]
        if section == "工作经历":
            experiences.append(current)
        elif section == "项目经历":
            projects.append(current)
        elif section == "教育经历":
            education.append(current)
        current = None
        bullets = []

    i = 0
    while i < len(lines):
        line = lines[i]
        if not line:
            i += 1
            continue
        if line in SECTION_MARKERS:
            flush_current()
            section = line
            i += 1
            continue
        if line in _SKIP_LABELS:
            i += 1
            continue

        if section in {"工作经历", "项目经历", "教育经历"}:
            entry = try_parse_entry(lines, i, section)
            if entry:
                flush_current()
                org, role, period, next_i = entry
                if section == "教育经历":
                    current = {"school": org, "degree": role, "period": period, "bullets": []}
                elif section == "项目经历":
                    current = {"name": org, "role": role, "period": period, "bullets": []}
                else:
                    current = {"company": org, "role": role, "period": period, "bullets": []}
                bullets = []
                i = next_i
                continue

            bullet = _clean_bullet(line)
            if bullet and current is not None:
                bullets.append(bullet)
            elif bullet and section == "工作经历" and experiences:
                # 无标题残留内容挂到上一段
                experiences[-1].setdefault("bullets", []).append(bullet)
            i += 1
            continue

        if section == "专业技能":
            parts = re.split(r"[、,，;；/|]", line)
            skills.extend([p.strip() for p in parts if p.strip() and len(p.strip()) >= 2])
            i += 1
            continue

        i += 1

    flush_current()
    # 去重 skills
    seen: set[str] = set()
    uniq_skills: list[str] = []
    for s in skills:
        if s not in seen:
            seen.add(s)
            uniq_skills.append(s)

    return {
        "experiences": experiences,
        "projects": projects,
        "education": education,
        "skills": uniq_skills,
    }
