"""
Module 5 (Part B) — Fast Local Semantic Timeline Search (Task A18)
Owner: TarakeshwaranV (Member A, 75% Backend)

Replaces the original repo's "stuff entire timeline into Gemini prompt" approach with
sub-second local TF-IDF cosine similarity + structured metadata filters (camera,
hazard_type, min_severity). Works 100% offline with zero GPU VRAM!
"""
from __future__ import annotations

from typing import List

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from backend.core.schemas import (
    AlertEvent,
    CommanderSearchHit,
    CommanderSearchRequest,
    CommanderSearchResponse,
    LLMProviderUsed,
    Severity,
)

_SEV_RANK = {
    Severity.INFO: 0,
    Severity.WARN: 1,
    Severity.HIGH: 2,
    Severity.CRITICAL: 3,
}


class SemanticTimelineSearch:
    """In-memory TF-IDF + metadata search index over AlertEvent history."""

    def __init__(self, max_events: int = 2000):
        self._events: List[AlertEvent] = []
        self._max_events = max_events

    def index(self, event: AlertEvent) -> None:
        self._events.append(event)
        if len(self._events) > self._max_events:
            self._events = self._events[-self._max_events :]

    def search(self, req: CommanderSearchRequest) -> CommanderSearchResponse:
        candidates = self._events
        if req.camera_id:
            candidates = [e for e in candidates if e.camera_id == req.camera_id]
        if req.hazard_type:
            candidates = [e for e in candidates if e.hazard_type == req.hazard_type]
        if req.min_severity:
            min_r = _SEV_RANK[req.min_severity]
            candidates = [e for e in candidates if _SEV_RANK[e.severity] >= min_r]

        if not candidates:
            return CommanderSearchResponse(
                query=req.query,
                total_hits=0,
                hits=[],
                answer="No matching events found in the timeline.",
                provider_used=LLMProviderUsed.LOCAL_OFFLINE,
            )

        docs = [
            f"{e.hazard_type.value.replace('_', ' ')} {e.severity.value} {e.camera_id} "
            f"{e.zone_id or ''} {e.summary}"
            for e in candidates
        ]
        safe_stops = ["the", "a", "an", "is", "was", "were", "in", "at", "on", "of", "for", "to", "and", "or", "when", "did", "what", "show", "me"]
        vec = TfidfVectorizer(stop_words=safe_stops, ngram_range=(1, 2))
        mat = vec.fit_transform(docs)
        q_vec = vec.transform([req.query])
        scores = cosine_similarity(q_vec, mat).flatten()

        ranked = sorted(enumerate(scores), key=lambda x: x[1], reverse=True)
        hits: List[CommanderSearchHit] = []
        for idx, sc in ranked[: req.limit]:
            if sc <= 0.0 and len(ranked) > req.limit:
                continue
            ev = candidates[idx]
            hits.append(CommanderSearchHit(
                alert_id=ev.alert_id,
                camera_id=ev.camera_id,
                hazard_type=ev.hazard_type,
                severity=ev.severity,
                timestamp_utc=ev.timestamp_utc,
                score=round(float(sc), 3),
                summary=ev.summary,
                redacted_snapshot_url=ev.redacted_snapshot_path,
            ))

        if not hits:
            answer = "I could not find any matching events in the timeline."
        else:
            top = hits[0]
            answer = (
                f"Found {len(hits)} matching event(s). Top match [{top.timestamp_utc}] "
                f"({top.camera_id}, {top.severity.value}): {top.summary}"
            )
        return CommanderSearchResponse(
            query=req.query,
            total_hits=len(hits),
            hits=hits,
            answer=answer,
            provider_used=LLMProviderUsed.LOCAL_OFFLINE,
        )
