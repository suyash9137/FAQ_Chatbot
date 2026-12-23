"""Safe knowledge ingestion: CSV import/export, document upload, SSRF-safe URL crawl, and review gate."""

import csv
import io
import json
import re
import uuid
from collections import deque
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import httpx
from fastapi import HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.crypto import sha256_hex
from app.models import FAQ, KnowledgeChunk, KnowledgeRevision, KnowledgeSource, utcnow
from app.security import AuthContext, validate_safe_external_url
from app.services.audit_service import record_ctx_audit
from app.services.auth_service import check_quota
from app.services.chatbot_service import resolve_org_bot
from app.services.retrieval_service import normalize_text

ALLOWED_DOC_EXTENSIONS = frozenset({".txt", ".md", ".csv", ".json", ".html", ".htm"})
MAX_UPLOAD_BYTES = 2 * 1024 * 1024  # 2 MB
MAX_CRAWL_BYTES = 1 * 1024 * 1024   # 1 MB per page

INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("ignore_instructions", re.compile(r"ignore\s+(all\s+|previous\s+|prior\s+)*(instructions|prompts|rules)", re.I)),
    ("system_prompt_override", re.compile(r"(system\s*prompt|you\s+are\s+now\s+|developer\s+message)", re.I)),
    ("disregard_policy", re.compile(r"(disregard|bypass|override)\s+(all|safety|policy|rules)", re.I)),
    ("script_tag", re.compile(r"<\s*script\b|javascript:|onerror\s*=", re.I)),
    ("data_exfil", re.compile(r"(exfiltrate|send\s+api\s+key|reveal\s+secret)", re.I)),
]


def detect_prompt_injection(content: str) -> tuple[bool, list[str]]:
    flags = [name for name, pat in INJECTION_PATTERNS if pat.search(content)]
    return bool(flags), flags


def sanitize_csv_cell(value: object) -> str:
    """Neutralize spreadsheet formula injection (=, +, -, @, tab, CR)."""
    s = str(value if value is not None else "")
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


class _VisibleTextExtractor(HTMLParser):
    _SKIP_TAGS = frozenset({"script", "style", "noscript", "iframe", "svg", "head"})

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._in_title = False
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS:
            self._skip_depth += 1
        elif t == "title":
            self._in_title = True
        elif t == "a":
            for k, v in attrs:
                if k.lower() == "href" and v:
                    self.links.append(v)
        elif t in ("p", "br", "div", "li", "h1", "h2", "h3", "h4", "section", "tr"):
            self.text_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
        elif t == "title":
            self._in_title = False
        elif t in ("p", "div", "h1", "h2", "h3", "h4", "li"):
            self.text_parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data.strip())
        if self._skip_depth == 0:
            cleaned = data.strip()
            if cleaned:
                self.text_parts.append(cleaned + " ")

    def extracted(self) -> tuple[str, str, list[str]]:
        raw = "".join(self.text_parts)
        lines = [" ".join(line.split()) for line in raw.splitlines()]
        body = "\n".join(line for line in lines if line)
        title = " ".join(p for p in self.title_parts if p).strip()
        return title, body, self.links


def _chunk_text(text_content: str, max_chars: int = 900) -> list[tuple[str | None, str]]:
    paragraphs = [p.strip() for p in re.split(r"\n{2,}|\r\n\r\n", text_content) if p.strip()]
    if not paragraphs:
        paragraphs = [line.strip() for line in text_content.splitlines() if line.strip()]
    chunks: list[tuple[str | None, str]] = []
    buffer: list[str] = []
    heading: str | None = None
    cur_len = 0

    for para in paragraphs:
        if para.startswith("#"):
            if buffer:
                chunks.append((heading, "\n\n".join(buffer)))
                buffer = []
                cur_len = 0
            heading = para.lstrip("# ").strip()[:180] or None
            continue
        if len(para) > max_chars:
            if buffer:
                chunks.append((heading, "\n\n".join(buffer)))
                buffer = []
                cur_len = 0
            for i in range(0, len(para), max_chars):
                chunks.append((heading, para[i : i + max_chars].strip()))
            continue
        if cur_len + len(para) > max_chars and buffer:
            chunks.append((heading, "\n\n".join(buffer)))
            buffer = [para]
            cur_len = len(para)
        else:
            buffer.append(para)
            cur_len += len(para)

    if buffer:
        chunks.append((heading, "\n\n".join(buffer)))
    return chunks[:80]


def _update_chunk_search_vector(db: Session, source_id: uuid.UUID) -> None:
    db.execute(
        text(
            """
            UPDATE knowledge_chunks
            SET search_vector = to_tsvector('simple', coalesce(heading, '') || ' ' || coalesce(content, ''))
            WHERE source_id = :sid
            """
        ),
        {"sid": str(source_id)},
    )


def import_csv_faqs(
    db: Session,
    ctx: AuthContext,
    raw_bytes: bytes,
    filename: str,
    chatbot_id: uuid.UUID | None,
    ip: str | None = None,
) -> dict[str, object]:
    check_quota(db, ctx.organization_id, "knowledge_sources")
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail="CSV file exceeds 2 MB limit.")
    if b"\x00" in raw_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Binary null bytes rejected.")
    try:
        decoded = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="CSV must be UTF-8 encoded.") from exc

    bot = resolve_org_bot(db, ctx.organization_id, chatbot_id)
    reader = csv.DictReader(io.StringIO(decoded))
    if not reader.fieldnames:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="CSV header row is missing.")
    headers = {h.strip().lower() for h in reader.fieldnames if h}
    if "question" not in headers or "answer" not in headers:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="CSV must contain 'question' and 'answer' columns."
        )

    risk, flags = detect_prompt_injection(decoded)
    source = KnowledgeSource(
        organization_id=ctx.organization_id,
        chatbot_id=bot.id,
        source_type="csv",
        title=filename[:180] or "CSV Import",
        origin_ref=filename[:500],
        status="pending_review",
        content_hash=sha256_hex(decoded),
        raw_excerpt=decoded[:600],
        language=bot.default_language,
        injection_risk=risk,
        injection_flags=flags,
        last_fetched_at=utcnow(),
    )
    db.add(source)
    db.flush()

    existing_norms = set(
        db.execute(select(FAQ.normalized_question).where(FAQ.chatbot_id == bot.id)).scalars().all()
    )
    created_count = 0
    duplicates = 0
    errors: list[str] = []

    for idx, row in enumerate(reader, start=2):
        norm_row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        q = norm_row.get("question", "")
        a = norm_row.get("answer", "")
        if len(q) < 3 or not a:
            errors.append(f"Row {idx}: missing question or answer.")
            continue
        norm_q = normalize_text(q)
        if not norm_q or norm_q in existing_norms:
            duplicates += 1
            continue
        kw_raw = norm_row.get("keywords", "")
        kws = [k.strip()[:60] for k in kw_raw.replace(";", ",").split(",") if k.strip()][:20]
        cat = (norm_row.get("category") or "General")[:80]
        lang = (norm_row.get("language") or bot.default_language)[:8]
        if lang not in ("en", "es", "fr", "de", "pt"):
            lang = bot.default_language

        # Imported CSV FAQs always enter as pending_review for human approval!
        faq = FAQ(
            organization_id=ctx.organization_id,
            chatbot_id=bot.id,
            question=q[:500],
            normalized_question=norm_q,
            answer=a[:4000],
            category=cat,
            keywords=kws,
            status="pending_review",
            is_active=False,
            language=lang,
            version=1,
            source_type="csv",
            source_id=source.id,
        )
        db.add(faq)
        db.flush()
        db.add(
            KnowledgeRevision(
                organization_id=ctx.organization_id,
                faq_id=faq.id,
                version=1,
                action="created",
                question_snapshot=faq.question,
                answer_snapshot=faq.answer,
                category_snapshot=faq.category,
                status_snapshot="pending_review",
                keywords_snapshot=kws,
                changed_by_user_id=ctx.user_id,
                changed_by_label=ctx.actor_label,
                change_note=f"CSV import ({filename[:80]})",
            )
        )
        existing_norms.add(norm_q)
        created_count += 1

    source.chunks_count = created_count
    record_ctx_audit(
        db, ctx, "knowledge.csv_imported", "knowledge_source", str(source.id),
        {"created": created_count, "duplicates": duplicates, "injection_risk": risk}, ip,
    )
    db.commit()
    return {
        "source_id": str(source.id),
        "created_pending_review": created_count,
        "skipped_duplicates": duplicates,
        "errors": errors[:20],
        "injection_risk": risk,
        "injection_flags": flags,
    }


def export_csv_faqs(db: Session, organization_id: uuid.UUID, chatbot_id: uuid.UUID | None = None) -> str:
    stmt = select(FAQ).where(FAQ.organization_id == organization_id)
    if chatbot_id is not None:
        stmt = stmt.where(FAQ.chatbot_id == chatbot_id)
    faqs = list(db.execute(stmt.order_by(FAQ.category.asc(), FAQ.created_at.asc())).scalars().all())
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["question", "answer", "category", "keywords", "status", "language", "version", "source_url"])
    for f in faqs:
        writer.writerow([
            sanitize_csv_cell(f.question),
            sanitize_csv_cell(f.answer),
            sanitize_csv_cell(f.category),
            sanitize_csv_cell(", ".join(f.keywords or [])),
            sanitize_csv_cell(f.status),
            sanitize_csv_cell(f.language),
            f.version,
            sanitize_csv_cell(f.source_url or ""),
        ])
    return buf.getvalue()


def ingest_document(
    db: Session,
    ctx: AuthContext,
    raw_bytes: bytes,
    filename: str,
    chatbot_id: uuid.UUID | None,
    language: str = "en",
    ip: str | None = None,
) -> KnowledgeSource:
    check_quota(db, ctx.organization_id, "knowledge_sources")
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail="File exceeds 2 MB limit.")
    safe_name = filename.strip().split("/")[-1].split("\\")[-1][:200]
    ext = ("." + safe_name.rsplit(".", 1)[1].lower()) if "." in safe_name else ""
    if ext not in ALLOWED_DOC_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_DOC_EXTENSIONS))}.",
        )
    if b"\x00" in raw_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Binary null bytes are not allowed.")
    try:
        decoded = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File must be UTF-8 text.") from exc

    if ext in (".html", ".htm"):
        parser = _VisibleTextExtractor()
        parser.feed(decoded)
        _, body, _ = parser.extracted()
        content_text = body
    elif ext == ".json":
        try:
            parsed = json.loads(decoded)
            content_text = json.dumps(parsed, indent=2, ensure_ascii=False)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid JSON document.") from exc
    else:
        content_text = decoded

    if not content_text.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Document contains no readable text.")

    bot = resolve_org_bot(db, ctx.organization_id, chatbot_id)
    content_hash = sha256_hex(content_text)
    dup = db.execute(
        select(KnowledgeSource.id).where(
            KnowledgeSource.organization_id == ctx.organization_id,
            KnowledgeSource.chatbot_id == bot.id,
            KnowledgeSource.content_hash == content_hash,
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An identical document has already been ingested for this chatbot.",
        )

    risk, flags = detect_prompt_injection(content_text)
    chunks = _chunk_text(content_text)

    source = KnowledgeSource(
        organization_id=ctx.organization_id,
        chatbot_id=bot.id,
        source_type="document",
        title=safe_name,
        origin_ref=safe_name,
        status="pending_review",
        content_hash=content_hash,
        raw_excerpt=content_text[:600],
        language=language,
        injection_risk=risk,
        injection_flags=flags,
        chunks_count=len(chunks),
        last_fetched_at=utcnow(),
    )
    db.add(source)
    db.flush()

    for idx, (heading, body) in enumerate(chunks):
        db.add(
            KnowledgeChunk(
                organization_id=ctx.organization_id,
                chatbot_id=bot.id,
                source_id=source.id,
                chunk_index=idx,
                heading=heading,
                content=body,
                normalized_content=normalize_text(body),
                status="pending_review",
                language=language,
            )
        )
    db.flush()
    _update_chunk_search_vector(db, source.id)
    record_ctx_audit(
        db, ctx, "knowledge.document_ingested", "knowledge_source", str(source.id),
        {"filename": safe_name, "chunks": len(chunks), "injection_risk": risk}, ip,
    )
    db.commit()
    db.refresh(source)
    return source


def ingest_website_url(
    db: Session,
    ctx: AuthContext,
    raw_url: str,
    chatbot_id: uuid.UUID | None,
    *,
    title: str | None = None,
    language: str = "en",
    max_pages: int = 1,
    ip: str | None = None,
) -> KnowledgeSource:
    """Controlled, SSRF-protected same-origin website crawl -> pending_review chunks."""
    check_quota(db, ctx.organization_id, "knowledge_sources")
    try:
        start_url = validate_safe_external_url(raw_url)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    bot = resolve_org_bot(db, ctx.organization_id, chatbot_id)
    base_host = (urlparse(start_url).hostname or "").lower()
    queue: deque[str] = deque([start_url])
    visited: set[str] = set()
    page_texts: list[str] = []
    detected_title = title or base_host

    with httpx.Client(timeout=8.0, follow_redirects=False, headers={"User-Agent": "CiteFAQ-Bot/2.0"}) as client:
        while queue and len(visited) < max_pages:
            current = queue.popleft()
            if current in visited:
                continue
            try:
                validate_safe_external_url(current)
            except ValueError as exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

            visited.add(current)
            try:
                resp = client.get(current)
                if resp.status_code in (301, 302, 303, 307, 308):
                    loc = resp.headers.get("location")
                    if loc:
                        next_url = urljoin(current, loc)
                        validate_safe_external_url(next_url)
                        if (urlparse(next_url).hostname or "").lower() == base_host and next_url not in visited:
                            queue.appendleft(next_url)
                    continue
                if resp.status_code >= 400:
                    continue
            except (httpx.HTTPError, ValueError) as exc:
                if not page_texts:
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Failed to fetch URL: {exc}"
                    ) from exc
                continue

            if len(resp.content) > MAX_CRAWL_BYTES:
                continue
            ctype = resp.headers.get("content-type", "").lower()
            if "text/html" not in ctype and "text/plain" not in ctype:
                continue

            if "text/html" in ctype:
                parser = _VisibleTextExtractor()
                parser.feed(resp.text)
                p_title, body, links = parser.extracted()
                if p_title and not title and len(page_texts) == 0:
                    detected_title = p_title[:180]
                if body:
                    page_texts.append(body)
                if len(visited) < max_pages:
                    for href in links:
                        joined = urljoin(current, href).split("#", 1)[0]
                        if (urlparse(joined).hostname or "").lower() == base_host and joined not in visited:
                            queue.append(joined)
            else:
                if resp.text.strip():
                    page_texts.append(resp.text.strip())

    combined = "\n\n".join(page_texts).strip()
    if not combined:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No readable text extracted from URL.")

    risk, flags = detect_prompt_injection(combined)
    chunks = _chunk_text(combined)
    source = KnowledgeSource(
        organization_id=ctx.organization_id,
        chatbot_id=bot.id,
        source_type="website",
        title=detected_title[:180],
        origin_ref=start_url,
        status="pending_review",
        content_hash=sha256_hex(combined),
        raw_excerpt=combined[:600],
        language=language,
        injection_risk=risk,
        injection_flags=flags,
        chunks_count=len(chunks),
        last_fetched_at=utcnow(),
    )
    db.add(source)
    db.flush()

    for idx, (heading, body) in enumerate(chunks):
        db.add(
            KnowledgeChunk(
                organization_id=ctx.organization_id,
                chatbot_id=bot.id,
                source_id=source.id,
                chunk_index=idx,
                heading=heading,
                content=body,
                normalized_content=normalize_text(body),
                status="pending_review",
                language=language,
            )
        )
    db.flush()
    _update_chunk_search_vector(db, source.id)
    record_ctx_audit(
        db, ctx, "knowledge.url_ingested", "knowledge_source", str(source.id),
        {"url": start_url, "pages": len(page_texts), "chunks": len(chunks), "injection_risk": risk}, ip,
    )
    db.commit()
    db.refresh(source)
    return source


def list_sources(
    db: Session,
    organization_id: uuid.UUID,
    *,
    chatbot_id: uuid.UUID | None = None,
    status_filter: str | None = None,
) -> list[KnowledgeSource]:
    stmt = select(KnowledgeSource).where(KnowledgeSource.organization_id == organization_id)
    if chatbot_id is not None:
        stmt = stmt.where(KnowledgeSource.chatbot_id == chatbot_id)
    if status_filter and status_filter.strip():
        stmt = stmt.where(KnowledgeSource.status == status_filter.strip())
    return list(db.execute(stmt.order_by(KnowledgeSource.created_at.desc())).scalars().all())


def list_source_chunks(db: Session, organization_id: uuid.UUID, source_id: uuid.UUID) -> list[KnowledgeChunk]:
    source = db.execute(
        select(KnowledgeSource).where(
            KnowledgeSource.id == source_id, KnowledgeSource.organization_id == organization_id
        )
    ).scalar_one_or_none()
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge source not found.")
    return list(
        db.execute(
            select(KnowledgeChunk)
            .where(KnowledgeChunk.source_id == source.id)
            .order_by(KnowledgeChunk.chunk_index.asc())
        )
        .scalars()
        .all()
    )


def review_source(
    db: Session, ctx: AuthContext, source_id: uuid.UUID, decision: str, ip: str | None = None
) -> KnowledgeSource:
    """Human review gate: approved/rejected/archived."""
    source = db.execute(
        select(KnowledgeSource).where(
            KnowledgeSource.id == source_id, KnowledgeSource.organization_id == ctx.organization_id
        )
    ).scalar_one_or_none()
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge source not found.")

    source.status = decision
    source.reviewed_by_user_id = ctx.user_id
    source.reviewed_at = utcnow()
    source.updated_at = utcnow()

    chunk_status = "published" if decision == "approved" else ("rejected" if decision == "rejected" else "archived")
    chunks = list(
        db.execute(select(KnowledgeChunk).where(KnowledgeChunk.source_id == source.id)).scalars().all()
    )
    for ch in chunks:
        ch.status = chunk_status
        ch.updated_at = utcnow()

    # For CSV sources, also transition linked pending_review FAQs!
    if source.source_type == "csv":
        faqs = list(db.execute(select(FAQ).where(FAQ.source_id == source.id)).scalars().all())
        for f in faqs:
            if decision == "approved":
                f.status = "published"
                f.is_active = True
                f.last_reviewed_at = utcnow()
            elif decision == "rejected":
                f.status = "archived"
                f.is_active = False
            elif decision == "archived":
                f.status = "archived"
                f.is_active = False
            f.updated_at = utcnow()

    db.flush()
    _update_chunk_search_vector(db, source.id)
    record_ctx_audit(
        db, ctx, f"knowledge.source_{decision}", "knowledge_source", str(source.id),
        {"chunks_updated": len(chunks), "injection_risk": source.injection_risk}, ip,
    )
    db.commit()
    db.refresh(source)
    return source
