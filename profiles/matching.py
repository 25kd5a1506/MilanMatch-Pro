"""Transparent rule-based compatibility scoring for demonstration profiles."""

import re


def _normalise(value):
    return re.sub(r"\s+", " ", value.casefold()).strip()


def _tokens(value):
    return set(re.findall(r"\w+", _normalise(value)))


def _jaccard(left, right):
    union = left | right
    return len(left & right) / len(union) if union else 0


def _field_similarity(field, left, right):
    if field == "city":
        left = left.split(",", maxsplit=1)[0].strip()
        right = right.split(",", maxsplit=1)[0].strip()
    return _jaccard(_tokens(left), _tokens(right))


def compatibility(profile, candidate):
    if profile is None or candidate is None:
        return {
            "score": 0,
            "is_calculable": False,
            "common_interests": [],
            "factors": ["Complete both profiles to calculate compatibility"],
            "insight": "Add profile details to calculate a meaningful score.",
        }

    profile_interests = {_normalise(item) for item in profile.interest_list if _normalise(item)}
    candidate_interests = {_normalise(item) for item in candidate.interest_list if _normalise(item)}
    common = sorted(profile_interests & candidate_interests)

    factors = []
    earned = 0
    available = 0
    if profile_interests and candidate_interests:
        available += 40
        interest_similarity = _jaccard(profile_interests, candidate_interests)
        earned += 40 * interest_similarity
        if common:
            factors.append(f"{len(common)} shared interest{'s' if len(common) != 1 else ''}")

    for label, field, points in (
        ("Education", "education", 15),
        ("Profession", "profession", 15),
        ("City", "city", 15),
        ("Lifestyle", "lifestyle_preferences", 15),
    ):
        left = _normalise(getattr(profile, field) or "")
        right = _normalise(getattr(candidate, field) or "")
        if not left or not right:
            continue

        available += points
        similarity = _field_similarity(field, left, right)
        earned += points * similarity
        if similarity == 1:
            factors.append(f"Similar {label.lower()}")
        elif similarity > 0:
            factors.append(f"Related {label.lower()} ({round(similarity * 100)}% similarity)")

    is_calculable = available > 0
    score = round(earned / available * 100) if is_calculable else 0
    if not factors:
        factors.append("No matching details found yet" if available else "Add profile details to compare")
    if not is_calculable:
        factors.append("Add more profile details to improve this score")
    insight = (
        "Score is based on details available in both profiles; missing fields are excluded. "
        "This is a useful conversation starter—not a scientifically validated prediction."
        if is_calculable
        else "This score uses the profile details currently available. Add interests or more details to improve it."
    )
    return {
        "score": max(0, min(score, 100)),
        "is_calculable": is_calculable,
        "common_interests": common,
        "factors": factors,
        "insight": insight,
    }
