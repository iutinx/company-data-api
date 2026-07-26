from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from rapidfuzz.fuzz import token_sort_ratio

from shared.normalize import normalize_name

WEIGHTS = {"domain": 0.35, "phone": 0.25, "facebook": 0.25, "name": 0.15}
CONTRADICTION_PENALTY = 0.65
NAME_CONTRADICTION_THRESHOLD = 0.35
HIGH_TIER_MIN = 0.70
MEDIUM_TIER_MIN = 0.45
HIGH_TIER_MIN_FIELDS = 2


@dataclass
class ScoredCandidate:
    domain: str
    commercial_name: str
    phones: list[str]
    socials: dict
    address_raw: str | None
    final_score: float
    confidence_tier: str
    matched_fields: list[str] = field(default_factory=list)
    contradicting_fields: list[str] = field(default_factory=list)
    positive_fields: int = 0
    name_contribution: float = 0.0


def _field_contribution(field_name: str, candidate: dict, query: dict) -> float:
    if field_name == "domain":
        return 1.0 if candidate.get("domain") == query.get("domain") else 0.0

    if field_name == "phone":
        query_phone = query.get("phone")
        if not query_phone:
            return 0.0
        return 1.0 if query_phone in candidate.get("phones", []) else 0.0

    if field_name == "facebook":
        query_fb = query.get("facebook")
        if not query_fb:
            return 0.0
        stored_fb = (candidate.get("socials") or {}).get("facebook_handle")
        return 1.0 if stored_fb == query_fb else 0.0

    if field_name == "name":
        query_name = query.get("_normalized_name", "")
        if not query_name:
            return 0.0

        aliases = []
        cn = candidate.get("commercial_name", "")
        if cn:
            aliases.append(cn)
        ln = candidate.get("legal_name", "")
        if ln:
            aliases.append(ln)
        for v in candidate.get("name_variants", []):
            if v:
                aliases.append(v)

        best = 0.0
        for alias in aliases:
            normalized_alias = normalize_name(alias)
            if not normalized_alias:
                continue
            score = token_sort_ratio(query_name, normalized_alias) / 100.0
            if score > best:
                best = score
        return best

    return 0.0


def _is_present(field_name: str, query: dict) -> bool:
    if field_name == "name":
        return bool(query.get("_normalized_name"))
    return query.get(field_name) is not None


def _is_contradicting(field_name: str, contribution: float) -> bool:
    if field_name == "name":
        return contribution < NAME_CONTRADICTION_THRESHOLD
    return contribution == 0.0


def _is_positive(field_name: str, contribution: float) -> bool:
    if field_name == "name":
        return contribution >= NAME_CONTRADICTION_THRESHOLD
    return contribution > 0.0


def _confidence_tier(final_score: float, positive_fields: int) -> str:
    if final_score >= HIGH_TIER_MIN and positive_fields >= HIGH_TIER_MIN_FIELDS:
        return "high"
    if final_score >= MEDIUM_TIER_MIN or (
        final_score >= HIGH_TIER_MIN and positive_fields == 1
    ):
        return "medium"
    return "low"


def score_candidates(
    query: dict[str, Any], candidates: list[dict]
) -> list[ScoredCandidate]:
    scored = []

    for candidate in candidates:
        present_fields = [f for f in WEIGHTS if _is_present(f, query)]
        if not present_fields:
            continue

        contributions = {}
        for f in present_fields:
            contributions[f] = _field_contribution(f, candidate, query)

        raw_score = sum(WEIGHTS[f] * contributions[f] for f in present_fields)
        max_possible = sum(WEIGHTS[f] for f in present_fields)
        normalized_score = raw_score / max_possible if max_possible > 0 else 0.0

        contradicting = [f for f in present_fields if _is_contradicting(f, contributions[f])]
        num_contradictions = len(contradicting)
        final_score = normalized_score * (CONTRADICTION_PENALTY ** num_contradictions)

        positive_count = sum(
            1 for f in present_fields if _is_positive(f, contributions[f])
        )

        matched = [f for f in present_fields if _is_positive(f, contributions[f])]
        contradicting_list = [f for f in present_fields if _is_contradicting(f, contributions[f])]

        tier = _confidence_tier(final_score, positive_count)

        scored.append(
            ScoredCandidate(
                domain=candidate.get("domain", ""),
                commercial_name=candidate.get("commercial_name", ""),
                phones=candidate.get("phones", []),
                socials=candidate.get("socials", {}),
                address_raw=candidate.get("address_raw"),
                final_score=round(final_score, 4),
                confidence_tier=tier,
                matched_fields=matched,
                contradicting_fields=contradicting_list,
                positive_fields=positive_count,
                name_contribution=contributions.get("name", 0.0),
            )
        )

    scored.sort(
        key=lambda s: (-s.final_score, -s.positive_fields, -s.name_contribution, s.domain)
    )
    return scored


def compute_conflicting_signals(scored: list[ScoredCandidate]) -> bool:
    if len(scored) < 2:
        return False

    top = scored[0]
    runner_up = scored[1]

    for field_name in ["domain", "phone", "facebook", "name"]:
        top_score = WEIGHTS[field_name] if field_name in top.matched_fields else 0.0
        runner_score = (
            WEIGHTS[field_name] if field_name in runner_up.matched_fields else 0.0
        )
        if runner_score - top_score >= 0.40:
            return True

    return False


def build_match_response(
    query: dict[str, Any], scored: list[ScoredCandidate]
) -> dict:
    if not scored:
        return {
            "match_status": "no_match",
            "confidence": 0.0,
            "confidence_tier": "no_match",
            "matched_fields": [],
            "contradicting_fields": [],
            "conflicting_signals": False,
            "company": None,
            "alternate_candidates": [],
        }

    top = scored[0]
    conflicting = compute_conflicting_signals(scored)

    if top.confidence_tier == "high":
        match_status = "matched"
    elif top.confidence_tier == "medium":
        match_status = "matched"
    else:
        match_status = "low_confidence"

    alternates = []
    for s in scored[1:3]:
        alternates.append(
            {
                "domain": s.domain,
                "confidence": s.final_score,
            }
        )

    return {
        "match_status": match_status,
        "confidence": top.final_score,
        "confidence_tier": top.confidence_tier,
        "matched_fields": top.matched_fields,
        "contradicting_fields": top.contradicting_fields,
        "conflicting_signals": conflicting,
        "company": {
            "domain": top.domain,
            "commercial_name": top.commercial_name,
            "phones": top.phones,
            "socials": top.socials,
            "address_raw": top.address_raw,
        },
        "alternate_candidates": alternates,
    }
