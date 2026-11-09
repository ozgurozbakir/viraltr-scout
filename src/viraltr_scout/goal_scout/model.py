from __future__ import annotations

import copy
import json
import math
import re
from datetime import date, datetime, timezone
from urllib.parse import urlsplit

VERSION = 1
WEIGHTS = {"aesthetic": 30, "historical": 25, "hook": 20, "story": 15, "av": 10}
CORE = ("player", "team", "opponent", "competition", "match_date", "minute",
        "score_before", "score_after", "final_score")
RIGHTS = {"NOT_CHECKED", "RIGHTS_HOLDER_IDENTIFIED", "PERMISSION_REQUESTED",
          "PERMISSION_GRANTED", "REVIEW_REQUIRED", "REJECTED"}
CATEGORIES = {"free_kick", "volley", "bicycle_kick", "long_range", "individual",
              "team_play", "header", "late_goal", "historic", "backheel", "other"}


class GoalError(ValueError):
    pass


def now():
    return datetime.now(timezone.utc).isoformat()


def load_json(text: str):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise GoalError(f"Duplicate key: {key}")
            result[key] = value
        return result
    def bad(value):
        raise GoalError(f"Invalid JSON number: {value}")
    try:
        return json.loads(text, object_pairs_hook=pairs, parse_constant=bad)
    except (json.JSONDecodeError, UnicodeError) as exc:
        raise GoalError("Invalid JSON") from exc


def url(value):
    if not isinstance(value, str):
        raise GoalError("Source URL must be text")
    parts = urlsplit(value)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        raise GoalError("Public HTTPS URL required; no embedded credentials")
    return value


def timestamp(value):
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError()
    except (ValueError, TypeError, AttributeError) as exc:
        raise GoalError("Timezone-aware ISO timestamp required") from exc


def score(scoring: dict):
    if not isinstance(scoring, dict) or set(scoring) != {*WEIGHTS, "reasons"}:
        raise GoalError("Scoring requires five components and reasons")
    reasons = scoring["reasons"]
    if not isinstance(reasons, dict):
        raise GoalError("Score reasons must be an object")
    known, maximum = 0, 0
    for key, limit in WEIGHTS.items():
        value = scoring[key]
        if value is None:
            continue
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= limit:
            raise GoalError(f"{key} outside 0..{limit}")
        if not isinstance(reasons.get(key), str) or not reasons[key].strip():
            raise GoalError(f"Missing reason: {key}")
        known += value
        maximum += limit
    return {"total": known if maximum == 100 else None, "known_points": known,
            "assessed_maximum": maximum, "complete": maximum == 100}


def validate_goal(data: dict):
    if not isinstance(data, dict):
        raise GoalError("Goal must be an object")
    g = copy.deepcopy(data)
    fields = {"schema_version", "id", "player", "team", "opponent", "competition", "season",
              "match_date", "minute", "score_before", "score_after", "final_score", "categories",
              "description", "historical_significance", "sources", "rights", "visual_suitability",
              "research_status", "production_status", "scoring", "updated_at", "revision"}
    if set(g) != fields:
        raise GoalError(f"Unexpected/missing fields: {sorted(set(g) ^ fields)}")
    if type(g["schema_version"]) is not int or g["schema_version"] != VERSION:
        raise GoalError("Unsupported goal schema")
    if not isinstance(g["id"], str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,63}", g["id"]):
        raise GoalError("Invalid goal ID")
    for key in ("player", "team", "opponent", "competition", "season", "description", "historical_significance"):
        if not isinstance(g[key], str) or not g[key].strip() or len(g[key]) > 3000:
            raise GoalError(f"Invalid {key}")
    if g["match_date"] is not None:
        try:
            d = date.fromisoformat(g["match_date"])
            if not 1999 <= d.year <= 2026:
                raise ValueError()
        except (TypeError, ValueError) as exc:
            raise GoalError("Date must be 1999-2026 ISO date or null") from exc
    minute = g["minute"]
    if minute is not None and (not isinstance(minute, str) or not re.fullmatch(r"(?:[1-9][0-9]?|1[01][0-9]|120)(?:\+[1-9][0-9]?)?", minute)):
        raise GoalError("Minute must be string 1..120 [+added time] or null")
    for key in ("score_before", "score_after", "final_score"):
        if g[key] is not None and (not isinstance(g[key], str) or not re.fullmatch(r"[0-9]{1,2}-[0-9]{1,2}", g[key])):
            raise GoalError("Scores must be team-opponent strings or null")
    if g["score_before"] is not None and g["score_after"] is not None:
        before, after = ([int(x) for x in g[k].split("-")] for k in ("score_before", "score_after"))
        if after != [before[0] + 1, before[1]]:
            raise GoalError("Scorer team score must increase by one")
    if g["final_score"] is not None and g["score_after"] is not None:
        final, after = ([int(x) for x in g[k].split("-")] for k in ("final_score", "score_after"))
        if any(f < a for f, a in zip(final, after)):
            raise GoalError("Final score precedes goal score")
    if not isinstance(g["categories"], list) or not g["categories"] or any(not isinstance(x, str) or x not in CATEGORIES for x in g["categories"]) or len(set(g["categories"])) != len(g["categories"]):
        raise GoalError("Invalid categories")
    if not isinstance(g["research_status"], str) or not isinstance(g["production_status"], str) or g["research_status"] not in {"unverified", "verified"} or g["production_status"] not in {"RESEARCH", "DRAFT", "REVIEW_REQUIRED"}:
        raise GoalError("Invalid workflow status")
    if not isinstance(g["visual_suitability"], str) or g["visual_suitability"] not in {"unassessed", "original_graphics", "licensed_footage"}:
        raise GoalError("Invalid visual suitability")
    if type(g["revision"]) is not int or g["revision"] < 0:
        raise GoalError("Invalid revision")
    timestamp(g["updated_at"])
    score(g["scoring"])
    if not isinstance(g["sources"], list) or len(g["sources"]) > 30:
        raise GoalError("Invalid sources")
    seen = set()
    for source in g["sources"]:
        if not isinstance(source, dict) or set(source) != {"url", "publisher", "accessed_at", "claims"}:
            raise GoalError("Source fields: url, publisher, accessed_at, claims")
        address = url(source["url"])
        if address in seen:
            raise GoalError("Duplicate source URL")
        seen.add(address)
        if not isinstance(source["publisher"], str) or not source["publisher"].strip():
            raise GoalError("Source publisher missing")
        timestamp(source["accessed_at"])
        if not isinstance(source["claims"], dict) or set(source["claims"]) - {*CORE, "description", "historical_significance"}:
            raise GoalError("Invalid source claims")
    if g["research_status"] == "verified":
        for field in CORE:
            publishers = {s["publisher"].strip().casefold() for s in g["sources"]
                          if s["claims"].get(field) == g[field]}
            domains = {urlsplit(s["url"]).hostname.removeprefix("www.") for s in g["sources"]
                       if s["claims"].get(field) == g[field]}
            if g[field] is None or len(publishers) < 2 or len(domains) < 2:
                raise GoalError(f"Two independent matching sources required: {field}")
    rights = g["rights"]
    if not isinstance(rights, dict) or set(rights) != {"status", "holder", "permission_evidence", "scope"} or not isinstance(rights["status"], str) or rights["status"] not in RIGHTS:
        raise GoalError("Invalid rights record")
    if rights["holder"] is not None and not isinstance(rights["holder"], str):
        raise GoalError("Invalid rights holder")
    if rights["permission_evidence"] is not None:
        url(rights["permission_evidence"])
    if not isinstance(rights["scope"], dict):
        raise GoalError("Rights scope must be object")
    if len(json.dumps(g, ensure_ascii=False, allow_nan=False).encode()) > 65536:
        raise GoalError("Goal exceeds 64 KiB")
    return g


def production_gate(goal: dict, route: str, *, commercial=True, territory="TR", on_date=None):
    g = validate_goal(goal)
    if g["research_status"] != "verified":
        raise GoalError("Verified facts required before production")
    if route == "original_graphics":
        return {"route": route, "external_footage": False, "review_required": True,
                "label": "Temsili canlandırma; konumlar şematiktir."}
    if route != "licensed_footage":
        raise GoalError("Unknown production route")
    r, day = g["rights"], on_date or date.today().isoformat()
    s = r["scope"]
    try:
        permitted = (r["status"] == "PERMISSION_GRANTED" and r["holder"] and r["permission_evidence"]
                     and s["platform"] == "YouTube/Shorts" and s["commercial"] is commercial
                     and territory in s["territories"] and s["editing"] is True
                     and s["audio_cleared"] is True and s["commentary_cleared"] is True
                     and isinstance(s["attribution"], str) and s["attribution"].strip()
                     and date.fromisoformat(s["valid_from"]) <= date.fromisoformat(day) <= date.fromisoformat(s["valid_until"]))
    except (KeyError, TypeError, ValueError):
        permitted = False
    if not permitted:
        raise GoalError("Footage blocked: explicit scoped written permission required")
    return {"route": route, "external_footage": True, "review_required": True}
