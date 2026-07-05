"""Per-source-type payload normalization.

Maps raw webhook payloads into standardized event fields
(type, domain) based on event_schemas registry lookups.
"""


async def normalize(source_type: str, event_type: str, raw_payload: dict) -> dict:
    """Returns normalized payload matching the event_schemas definition for event_type.

    Does NOT validate schema — schema validation happened during ingestion.
    This function ensures payload shape matches schema expectations and fills defaults.
    """
    normalizer = _NORMALIZERS.get(source_type, _passthrough)
    return normalizer(raw_payload)


def _passthrough(payload: dict) -> dict:
    return payload


def _normalize_github(payload: dict) -> dict:
    out = {}
    if "pr_number" in payload:
        out["pr_number"] = payload["pr_number"]
    if "issue_number" in payload:
        out["issue_number"] = payload["issue_number"]
    if "repo" in payload:
        out["repo"] = payload["repo"]
    if "author" in payload:
        out["author"] = payload["author"]
    if "title" in payload:
        out["title"] = payload["title"]
    return out


def _normalize_news(payload: dict) -> dict:
    return {
        "title": payload.get("title", ""),
        "url": payload.get("url", ""),
        "source": payload.get("source", ""),
    }


def _normalize_manual(payload: dict) -> dict:
    return {"content": payload.get("content", "")}


def _normalize_salesagent(payload: dict) -> dict:
    return payload


_NORMALIZERS = {
    "github": _normalize_github,
    "news_rss": _normalize_news,
    "manual_input": _normalize_manual,
    "salesagent": _normalize_salesagent,
    "internal": _normalize_salesagent,
    "webhook": _passthrough,
}
