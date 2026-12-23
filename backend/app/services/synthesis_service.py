"""Optional provider-agnostic evidence synthesis boundary.

Defaults strictly to LLM_PROVIDER=none (verbatim deterministic extraction).
Any future LLM provider MUST return text derived strictly from supplied evidence
and still passes through verification_service before reaching users.
"""

from app.config import get_settings


def synthesize_from_evidence(query: str, evidence_text: str, source_title: str) -> str:
    """Return verbatim evidence unless an external provider is explicitly enabled."""
    settings = get_settings()
    if not settings.llm_configured:
        return evidence_text
    # Provider integration intentionally kept behind this interface; until wired with
    # verified credentials and grounding checks, always return verbatim evidence safely.
    _ = (query, source_title)
    return evidence_text
