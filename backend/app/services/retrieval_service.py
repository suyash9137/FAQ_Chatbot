"""Layered, deterministic & local-semantic retrieval engine.

Pipeline stages:
1. Query normalization & deterministic language detection (en, es, fr, de, pt)
2. Tier 1a: Exact normalized question matching
3. Tier 1b: Conservative keyword, token coverage, and optional Postgres FTS lexical matching
4. Tier 2: Local TF-IDF word cosine + character n-gram fallback over published FAQs & chunks
5. Candidate reranking & ambiguity margin guard
6. Contradiction detection across strong published candidates with divergent answers
7. Freshness exclusion (skips expired FAQs)
"""

import math
import re
import unicodedata
import uuid
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Literal

from app.models import FAQ, KnowledgeChunk

_NON_WORD_RE = re.compile(r"[^\w\s]+", re.UNICODE)
_MULTISPACE_RE = re.compile(r"\s+")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")

STOPWORDS_BY_LANG: dict[str, frozenset[str]] = {
    "en": frozenset(
        {
            "a", "an", "the", "is", "are", "was", "were", "am", "be", "been", "being",
            "do", "does", "did", "done", "will", "would", "shall", "should", "can", "could",
            "may", "might", "must", "have", "has", "had", "of", "to", "in", "on", "at", "for",
            "with", "by", "from", "as", "into", "about", "and", "or", "but", "if", "so",
            "that", "this", "these", "those", "it", "its", "i", "me", "my", "we", "our", "us",
            "you", "your", "they", "their", "them", "what", "which", "who", "whom", "whose",
            "when", "where", "why", "how", "please", "hi", "hello", "hey", "thanks", "thank",
            "just", "really", "very", "any", "some", "tell", "know", "need", "want", "get",
            "got", "offer", "give", "there", "here", "also", "else",
        }
    ),
    "es": frozenset(
        {
            "el", "la", "los", "las", "un", "una", "unos", "unas", "es", "son", "esta", "estan",
            "de", "del", "en", "a", "al", "por", "para", "con", "sin", "sobre", "y", "o", "pero",
            "que", "como", "cuando", "donde", "cual", "quien", "yo", "mi", "tu", "su", "nosotros",
            "puedo", "puedes", "puede", "hola", "gracias", "favor", "hay", "tiene", "tienen",
        }
    ),
    "fr": frozenset(
        {
            "le", "la", "les", "un", "une", "des", "est", "sont", "de", "du", "en", "a", "au",
            "aux", "pour", "par", "avec", "sans", "et", "ou", "mais", "que", "qui", "quoi",
            "comment", "quand", "ou", "je", "mon", "ma", "mes", "vous", "votre", "nous", "bonjour",
            "merci", "puis", "peux", "peut",
        }
    ),
    "de": frozenset(
        {
            "der", "die", "das", "ein", "eine", "ist", "sind", "war", "und", "oder", "aber",
            "in", "im", "am", "auf", "fur", "von", "mit", "zu", "zum", "zur", "wie", "was",
            "wann", "wo", "wer", "ich", "mein", "sie", "ihr", "wir", "bitte", "hallo", "danke",
            "kann", "konnen", "haben", "hat",
        }
    ),
    "pt": frozenset(
        {
            "o", "a", "os", "as", "um", "uma", "e", "sao", "de", "do", "da", "dos", "das",
            "em", "no", "na", "para", "por", "com", "sem", "ou", "mas", "que", "como", "quando",
            "onde", "qual", "quem", "eu", "meu", "minha", "voce", "seu", "sua", "ola", "obrigado",
            "posso", "pode",
        }
    ),
}

ALL_STOPWORDS: frozenset[str] = frozenset().union(*STOPWORDS_BY_LANG.values())


def normalize_text(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text).lower()
    normalized = normalized.replace("'", "").replace("\u2019", "")
    normalized = _NON_WORD_RE.sub(" ", normalized)
    return _MULTISPACE_RE.sub(" ", normalized).strip()


def detect_language(text: str, default: str = "en") -> str:
    norm = normalize_text(text)
    if not norm:
        return default
    words = norm.split(" ")
    best_lang = default
    best_hits = 0
    for lang, sw in STOPWORDS_BY_LANG.items():
        hits = sum(1 for w in words if w in sw)
        if hits > best_hits:
            best_hits = hits
            best_lang = lang
    return best_lang if best_hits >= 1 else default


def _singularize(token: str) -> str:
    if len(token) > 4 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 3 and token.endswith("s") and not token.endswith(("ss", "us", "is")):
        return token[:-1]
    return token


def tokenize(text: str, language: str | None = None) -> tuple[frozenset[str], list[str]]:
    norm = normalize_text(text)
    if not norm:
        return frozenset(), []
    stopwords = STOPWORDS_BY_LANG.get(language, ALL_STOPWORDS) if language else ALL_STOPWORDS
    tokens: list[str] = []
    for raw in norm.split(" "):
        if len(raw) < 2 or raw in stopwords:
            continue
        stem = _singularize(raw)
        if stem not in stopwords:
            tokens.append(stem)
    return frozenset(tokens), tokens


def _char_ngrams(text: str, n_min: int = 3, n_max: int = 4) -> Counter[str]:
    compact = f" {normalize_text(text)} "
    counts: Counter[str] = Counter()
    if len(compact.strip()) < n_min:
        return counts
    for n in range(n_min, n_max + 1):
        for i in range(0, len(compact) - n + 1):
            counts[compact[i : i + n]] += 1
    return counts


def _cosine_counter(a: Counter[str], b: Counter[str]) -> float:
    if not a or not b:
        return 0.0
    common = set(a) & set(b)
    if not common:
        return 0.0
    dot = sum(a[k] * b[k] for k in common)
    mag_a = math.sqrt(sum(v * v for v in a.values()))
    mag_b = math.sqrt(sum(v * v for v in b.values()))
    if mag_a == 0.0 or mag_b == 0.0:
        return 0.0
    return dot / (mag_a * mag_b)


def _jaccard_sets(a: frozenset[str], b: frozenset[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _extract_best_chunk_excerpt(query_tokens: frozenset[str], content: str) -> str:
    """Extract the most relevant verbatim paragraph/sentences from an approved chunk."""
    if len(content) <= 450:
        return content.strip()
    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(content) if s.strip()]
    if not sentences:
        return content[:450].strip()
    scored = []
    for idx, sent in enumerate(sentences):
        toks, _ = tokenize(sent)
        overlap = len(query_tokens & toks)
        scored.append((overlap, -idx, idx, sent))
    scored.sort(reverse=True)
    best_idx = scored[0][2]
    start = max(0, best_idx)
    end = min(len(sentences), best_idx + 2)
    excerpt = " ".join(sentences[start:end]).strip()
    return excerpt if len(excerpt) <= 600 else excerpt[:597] + "..."


@dataclass(frozen=True)
class CandidateRef:
    source_type: Literal["faq", "chunk"]
    id: uuid.UUID
    title: str
    score: float
    excerpt: str


@dataclass(frozen=True)
class RetrievalResult:
    matched: bool
    source_type: Literal["faq", "chunk", "none"]
    source_id: uuid.UUID | None
    faq_id: uuid.UUID | None
    match_type: Literal["exact", "keyword", "lexical", "semantic", "clarification", "fallback"]
    score: float | None
    language: str = "en"
    fallback_reason: str | None = None
    contradiction_detected: bool = False
    excerpt_override: str | None = None
    related_candidates: list[CandidateRef] = field(default_factory=list)
    query_tokens: list[str] = field(default_factory=list)


class LayeredFAQRetriever:
    """Two-tier deterministic-first retriever with local TF-IDF/n-gram fallback & contradiction checks."""

    def __init__(
        self,
        *,
        multi_token_min_score: float = 0.62,
        multi_token_min_coverage: float = 0.60,
        single_token_min_score: float = 0.60,
        semantic_min_score: float = 0.56,
        ambiguity_margin: float = 0.12,
        ambiguity_floor: float = 0.45,
    ) -> None:
        self.multi_token_min_score = multi_token_min_score
        self.multi_token_min_coverage = multi_token_min_coverage
        self.single_token_min_score = single_token_min_score
        self.semantic_min_score = semantic_min_score
        self.ambiguity_margin = ambiguity_margin
        self.ambiguity_floor = ambiguity_floor

    def retrieve(
        self,
        query: str,
        published_faqs: Sequence[FAQ],
        *,
        published_chunks: Sequence[KnowledgeChunk] = (),
        fts_boosts: dict[uuid.UUID, float] | None = None,
        retrieval_mode: str = "hybrid",
        preferred_language: str | None = None,
    ) -> RetrievalResult:
        now = datetime.now(timezone.utc)
        fresh_faqs = [
            f for f in published_faqs
            if (f.expires_at is None or f.expires_at > now)
        ]

        lang = preferred_language or detect_language(query)
        norm_q = normalize_text(query)
        if not norm_q:
            return RetrievalResult(False, "none", None, None, "fallback", None, lang, "empty_tokens")

        q_tokens_set, q_tokens_list = tokenize(query, language=lang)
        if not q_tokens_set:
            # Fallback to cross-language stopwords before declaring empty
            q_tokens_set, q_tokens_list = tokenize(query, language=None)

        if not fresh_faqs and not published_chunks:
            return RetrievalResult(False, "none", None, None, "fallback", None, lang, "no_match", query_tokens=q_tokens_list)

        # Tier 1a: Exact normalized question match
        exact_matches = [f for f in fresh_faqs if f.normalized_question == norm_q]
        if len(exact_matches) == 1:
            faq = exact_matches[0]
            return RetrievalResult(True, "faq", faq.id, faq.id, "exact", 1.0, faq.language or lang, None, query_tokens=q_tokens_list)
        if len(exact_matches) > 1:
            # Prefer matching language if multiple languages share identical text
            lang_exact = [f for f in exact_matches if f.language == lang]
            if len(lang_exact) == 1:
                faq = lang_exact[0]
                return RetrievalResult(True, "faq", faq.id, faq.id, "exact", 1.0, faq.language or lang, None, query_tokens=q_tokens_list)
            return RetrievalResult(
                False, "none", None, None, "clarification", 1.0, lang, "ambiguous",
                contradiction_detected=self._answers_contradict(exact_matches[0].answer, exact_matches[1].answer),
                related_candidates=[CandidateRef("faq", f.id, f.question, 1.0, f.answer[:160]) for f in exact_matches[:3]],
                query_tokens=q_tokens_list,
            )

        if not q_tokens_set:
            return RetrievalResult(False, "none", None, None, "fallback", None, lang, "empty_tokens")

        # Tier 1b: Conservative keyword & token overlap + optional Postgres FTS boost
        boosts = fts_boosts or {}
        scored_faqs: list[tuple[FAQ, float, bool]] = []
        for faq in fresh_faqs:
            score, eligible = self._score_faq_lexical(norm_q, q_tokens_set, faq, boosts.get(faq.id, 0.0))
            if score > 0:
                scored_faqs.append((faq, score, eligible))

        scored_faqs.sort(key=lambda item: item[1], reverse=True)

        if scored_faqs:
            best_faq, best_score, best_eligible = scored_faqs[0]
            if best_eligible:
                if len(scored_faqs) > 1:
                    runner_faq, runner_score, _ = scored_faqs[1]
                    if runner_score >= self.ambiguity_floor and (best_score - runner_score) < self.ambiguity_margin:
                        is_contradiction = self._answers_contradict(
                            best_faq.answer, runner_faq.answer, best_faq.question, runner_faq.question
                        )
                        return RetrievalResult(
                            False, "none", None, None, "clarification" if is_contradiction else "fallback",
                            round(best_score, 4), lang, "contradiction" if is_contradiction else "ambiguous",
                            contradiction_detected=is_contradiction,
                            related_candidates=[
                                CandidateRef("faq", best_faq.id, best_faq.question, round(best_score, 4), best_faq.answer[:160]),
                                CandidateRef("faq", runner_faq.id, runner_faq.question, round(runner_score, 4), runner_faq.answer[:160]),
                            ],
                            query_tokens=q_tokens_list,
                        )
                match_tier: Literal["keyword", "lexical"] = "keyword" if boosts.get(best_faq.id, 0.0) <= 0 else "lexical"
                # Keep "keyword" for high-signal pure keyword matches for v1 compatibility
                if boosts.get(best_faq.id, 0.0) < 0.05:
                    match_tier = "keyword"
                return RetrievalResult(
                    True, "faq", best_faq.id, best_faq.id, match_tier, round(best_score, 4),
                    best_faq.language or lang, None, query_tokens=q_tokens_list,
                )

        # Tier 2: Local semantic-like TF-IDF + char n-gram fallback (hybrid mode only)
        if retrieval_mode == "hybrid":
            tier2 = self._tier2_semantic_fallback(norm_q, q_tokens_set, q_tokens_list, lang, fresh_faqs, published_chunks)
            if tier2 is not None:
                return tier2

        best_partial = round(scored_faqs[0][1], 4) if scored_faqs else None
        return RetrievalResult(
            False, "none", None, None, "fallback", best_partial, lang, "no_match", query_tokens=q_tokens_list
        )

    def _answers_contradict(self, ans_a: str, ans_b: str, q_a: str = "", q_b: str = "") -> bool:
        neg_a = bool(re.search(r"\b(no|not|never|non-refundable|cannot|can't|dont|don't)\b", ans_a.lower()))
        neg_b = bool(re.search(r"\b(no|not|never|non-refundable|cannot|can't|dont|don't)\b", ans_b.lower()))
        if neg_a != neg_b:
            return True
        if q_a and q_b:
            qa, _ = tokenize(q_a)
            qb, _ = tokenize(q_b)
            ta, _ = tokenize(ans_a)
            tb, _ = tokenize(ans_b)
            if qa and qb and ta and tb and _jaccard_sets(qa, qb) >= 0.72 and _jaccard_sets(ta, tb) < 0.25:
                return True
        return False

    def _score_faq_lexical(
        self, norm_q: str, q_tokens: frozenset[str], faq: FAQ, fts_rank: float
    ) -> tuple[float, bool]:
        q_field_tokens, _ = tokenize(faq.question, language=faq.language or None)
        kw_phrases = [normalize_text(k) for k in (faq.keywords or []) if normalize_text(k)]
        kw_phrase_set = set(kw_phrases)
        kw_tokens_all: set[str] = set()
        for phrase in kw_phrases:
            t_set, _ = tokenize(phrase)
            kw_tokens_all.update(t_set)

        exact_keyword_hit = norm_q in kw_phrase_set
        union_tokens = q_field_tokens | kw_tokens_all
        matched_tokens = q_tokens & union_tokens
        if not matched_tokens and not exact_keyword_hit:
            return 0.0, False

        query_coverage = len(matched_tokens) / len(q_tokens)
        question_recall = (len(q_tokens & q_field_tokens) / len(q_field_tokens)) if q_field_tokens else 0.0
        kw_recall = (len(q_tokens & kw_tokens_all) / len(kw_tokens_all)) if kw_tokens_all else 0.0
        ref_recall = max(question_recall, kw_recall)

        padded_q = f" {norm_q} "
        phrase_hit = any(" " in p and f" {p} " in padded_q for p in kw_phrases)
        phrase_bonus = 0.10 if phrase_hit else 0.0
        fts_bonus = min(0.08, fts_rank * 0.2) if fts_rank > 0 else 0.0

        raw_score = 0.55 * query_coverage + 0.35 * ref_recall + phrase_bonus + fts_bonus
        if exact_keyword_hit:
            raw_score = max(raw_score, 0.78)
        elif len(q_tokens) == 1 and next(iter(q_tokens)) in kw_phrase_set:
            raw_score = max(raw_score, 0.72)
        score = min(0.99, raw_score)

        if len(q_tokens) == 1:
            eligible = exact_keyword_hit or (
                score >= self.single_token_min_score
                and (question_recall >= 0.50 or next(iter(q_tokens)) in kw_tokens_all)
            )
            return score, eligible

        eligible = exact_keyword_hit or (
            len(matched_tokens) >= 2
            and query_coverage >= self.multi_token_min_coverage
            and score >= self.multi_token_min_score
        )
        return score, eligible

    def _tier2_semantic_fallback(
        self,
        norm_q: str,
        q_tokens: frozenset[str],
        q_tokens_list: list[str],
        lang: str,
        faqs: Sequence[FAQ],
        chunks: Sequence[KnowledgeChunk],
    ) -> RetrievalResult | None:
        # Build lightweight IDF across corpus (FAQs + approved chunks)
        docs: list[tuple[Literal["faq", "chunk"], uuid.UUID, str, str, Counter[str], frozenset[str], str]] = []
        df: Counter[str] = Counter()

        for f in faqs:
            text_blob = f"{f.question} {' '.join(f.keywords or [])}"
            t_set, t_list = tokenize(text_blob)
            if not t_set:
                continue
            for t in t_set:
                df[t] += 1
            docs.append(("faq", f.id, f.question, f.answer, Counter(t_list), t_set, text_blob))

        for ch in chunks:
            text_blob = f"{ch.heading or ''} {ch.content}"
            t_set, t_list = tokenize(text_blob)
            if not t_set:
                continue
            for t in t_set:
                df[t] += 1
            title = ch.heading or f"Approved excerpt #{ch.chunk_index + 1}"
            docs.append(("chunk", ch.id, title, ch.content, Counter(t_list), t_set, text_blob))

        if not docs:
            return None

        n_docs = len(docs)
        q_ngrams = _char_ngrams(norm_q)
        q_tf = Counter(q_tokens_list)

        def tfidf_cosine(doc_tf: Counter[str]) -> float:
            common = set(q_tf) & set(doc_tf)
            if not common:
                return 0.0
            num = 0.0
            qa = 0.0
            db = 0.0
            for t, c in q_tf.items():
                idf = math.log((n_docs + 1) / (df.get(t, 0) + 1)) + 1.0
                qa += (c * idf) ** 2
            for t, c in doc_tf.items():
                idf = math.log((n_docs + 1) / (df.get(t, 0) + 1)) + 1.0
                db += (c * idf) ** 2
            for t in common:
                idf = math.log((n_docs + 1) / (df.get(t, 0) + 1)) + 1.0
                num += (q_tf[t] * idf) * (doc_tf[t] * idf)
            denom = math.sqrt(qa) * math.sqrt(db)
            return num / denom if denom > 0 else 0.0

        candidates: list[tuple[Literal["faq", "chunk"], uuid.UUID, str, str, float, float]] = []
        for s_type, s_id, title, content, doc_tf, doc_tset, blob in docs:
            # Require at least one lexical anchor OR strong near-duplicate char n-gram match
            # so unrelated queries can never pass via generic character overlap.
            shared_tokens = q_tokens & doc_tset
            coverage = len(shared_tokens) / len(q_tokens)
            if len(q_tokens) >= 3 and len(shared_tokens) < 2 and coverage < 0.5:
                # Allow typo-tolerant match only on very high char similarity
                ngram_sim = _cosine_counter(q_ngrams, _char_ngrams(title))
                if ngram_sim < 0.72:
                    continue
            elif not shared_tokens:
                ngram_sim = _cosine_counter(q_ngrams, _char_ngrams(title))
                if ngram_sim < 0.74:
                    continue
            else:
                ngram_sim = _cosine_counter(q_ngrams, _char_ngrams(title if s_type == "faq" else blob[:320]))

            vec_sim = tfidf_cosine(doc_tf)
            combined = min(0.89, 0.55 * vec_sim + 0.30 * coverage + 0.15 * ngram_sim)
            if combined >= self.semantic_min_score:
                candidates.append((s_type, s_id, title, content, combined, coverage))

        if not candidates:
            return None

        candidates.sort(key=lambda item: item[4], reverse=True)
        top = candidates[0]
        if len(candidates) > 1:
            runner = candidates[1]
            if (top[4] - runner[4]) < 0.10:
                contradict = self._answers_contradict(top[3], runner[3])
                return RetrievalResult(
                    False, "none", None, None, "clarification" if contradict else "fallback",
                    round(top[4], 4), lang, "contradiction" if contradict else "ambiguous",
                    contradiction_detected=contradict,
                    related_candidates=[
                        CandidateRef(top[0], top[1], top[2], round(top[4], 4), top[3][:160]),
                        CandidateRef(runner[0], runner[1], runner[2], round(runner[4], 4), runner[3][:160]),
                    ],
                    query_tokens=q_tokens_list,
                )

        excerpt = _extract_best_chunk_excerpt(q_tokens, top[3]) if top[0] == "chunk" else None
        return RetrievalResult(
            True,
            top[0],
            top[1],
            top[1] if top[0] == "faq" else None,
            "semantic",
            round(top[4], 4),
            lang,
            None,
            excerpt_override=excerpt,
            query_tokens=q_tokens_list,
        )


default_retriever = LayeredFAQRetriever()
