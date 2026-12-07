"""The response contract checks traceability, not legal entailment."""

from dataclasses import dataclass
from copy import deepcopy
import json

from backend.retrieval.search import SearchResult
from backend.retrieval.source_scope import require_answer_source


class GenerationError(ValueError):
    """An answer cannot be generated or safely parsed for display."""


@dataclass(frozen=True)
class Evidence:
    id: str
    section_id: str
    text: str
    source: dict
    section_number: int | None
    page_spans: list[dict]
    warnings: list[str]
    provision_label: str | None = None


def make_evidence(result: SearchResult) -> tuple[Evidence, ...]:
    """Use complete parents; never trim a qualification to fit a prompt."""
    evidence = []
    seen = set()
    for parent in result.parent_sections:
        require_answer_source(parent["source"].get("document_id", ""), parent["source"].get("sha256", ""))
        if parent["section_id"] in seen:
            continue
        seen.add(parent["section_id"])
        if parent["section_number"] is None and not parent.get("provision_label"):
            continue
        evidence.append(Evidence(f"E{len(evidence) + 1}", parent["section_id"], parent["text"],
                                 parent["source"], parent["section_number"],
                                 list(parent["page_spans"]), list(parent["warnings"]), parent.get("provision_label")))
    return tuple(evidence)


PRESENTATION_VERSION = "3"
SUPPORTIVE_OPENINGS = ("", "I'm sorry you're dealing with this.", "That sounds difficult to deal with.")


LIMITATION_NOTICES = [
    "Current amendments and commencement have not been verified.",
    "The supplied evidence does not establish the requested information.",
    "Material facts are missing; an individual conclusion cannot be drawn.",
    "Only the supplied source snapshot was considered.",
    "Legal information, not definitive legal advice.",
]


ANSWER_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "status": {"type": "string", "enum": ["answered", "needs_clarification", "insufficient_evidence"]},
        "claims": {"type": "array", "maxItems": 6, "items": {
            "type": "object", "additionalProperties": False,
            "properties": {
                "text": {"type": "string", "minLength": 1, "maxLength": 1200},
                "evidence": {"type": "array", "minItems": 1, "maxItems": 5, "items": {
                    "type": "object", "additionalProperties": False,
                    "properties": {"id": {"type": "string"},
                                   "supporting_quote": {"type": "string", "minLength": 12, "maxLength": 1600}},
                    "required": ["id", "supporting_quote"]}},
            }, "required": ["text", "evidence"]}},
        "clarifying_questions": {"type": "array", "maxItems": 3,
                                 "items": {"type": "string", "minLength": 1, "maxLength": 500}},
        "limitations": {"type": "array", "minItems": 1, "maxItems": 5,
                        "items": {"type": "string", "enum": LIMITATION_NOTICES}},
    },
    "required": ["status", "claims", "clarifying_questions", "limitations"],
}
# Background has exactly the same citation shape, with a smaller output budget.
# It may be empty for any status; no extra generation step is needed.
ANSWER_SCHEMA["properties"]["background"] = {
    **deepcopy(ANSWER_SCHEMA["properties"]["claims"]), "maxItems": 2,
}
ANSWER_SCHEMA["required"].append("background")


def constrained_answer_schema() -> dict:
    """Express the same status rules in Ollama's generation grammar as in validation."""
    alternatives = []
    for status in ANSWER_SCHEMA["properties"]["status"]["enum"]:
        branch = deepcopy(ANSWER_SCHEMA)
        properties = branch["properties"]
        properties["status"] = {"type": "string", "const": status}
        if status == "answered":
            properties["claims"]["minItems"] = 1
        else:
            properties["claims"]["maxItems"] = 0
        if status == "needs_clarification":
            properties["clarifying_questions"]["minItems"] = 1
        else:
            properties["clarifying_questions"]["maxItems"] = 0
        alternatives.append(branch)
    return {"anyOf": alternatives}


def _object(value: object, keys: set[str]) -> dict:
    if not isinstance(value, dict) or set(value) != keys:
        raise GenerationError("Generated response has missing or unexpected fields.")
    return value


def _strings(value: object, *, maximum: int, length: int, minimum: int = 0) -> list[str]:
    if (not isinstance(value, list) or not minimum <= len(value) <= maximum
            or any(not isinstance(item, str) or not item.strip() or len(item) > length for item in value)):
        raise GenerationError("Generated response has invalid text fields.")
    return value


def parse_answer_object(content: str) -> dict:
    """Parse the shared root contract, rejecting duplicate keys at every depth."""
    try:
        # Reject duplicate JSON keys rather than silently replacing a field.
        def unique_pairs(pairs):
            record = {}
            for key, value in pairs:
                if key in record:
                    raise GenerationError("Generated response contains duplicate fields.")
                record[key] = value
            return record

        answer = json.loads(content, object_pairs_hook=unique_pairs)
        keys = set(ANSWER_SCHEMA["required"])
        if isinstance(answer, dict) and "supportive_opening" in answer:
            keys.add("supportive_opening")
            if answer["supportive_opening"] not in SUPPORTIVE_OPENINGS:
                raise GenerationError("Supportive openings must not contain uncited advice or assurances.")
        return _object(answer, keys)
    except (ValueError, TypeError, RecursionError) as exc:
        raise GenerationError("Generated response is not a valid answer object.") from exc


def validate_answer(content: str, evidence: tuple[Evidence, ...]) -> dict:
    answer = parse_answer_object(content)
    status = answer["status"]
    if not isinstance(status, str) or status not in ANSWER_SCHEMA["properties"]["status"]["enum"]:
        raise GenerationError("Generated response has an invalid status.")
    questions = _strings(answer["clarifying_questions"], maximum=3, length=500)
    _strings(answer["limitations"], maximum=5, length=700, minimum=1)
    if any(notice not in LIMITATION_NOTICES for notice in answer["limitations"]):
        raise GenerationError("Limitations must use predefined coverage notices; cite legal explanations in background.")
    claims = answer["claims"]
    if not isinstance(claims, list) or len(claims) > 6:
        raise GenerationError("Generated response has invalid claims.")
    if ((status == "answered" and (not claims or questions))
            or (status != "answered" and claims)
            or (status == "needs_clarification" and not questions)
            or (status == "insufficient_evidence" and questions)):
        raise GenerationError("Generated response contradicts its status.")
    background = answer["background"]
    if not isinstance(background, list) or len(background) > 2:
        raise GenerationError("Generated response has invalid background.")
    by_id = {item.id: item for item in evidence}
    for claim in claims + background:
        _object(claim, {"text", "evidence"})
        _strings([claim["text"]], maximum=1, length=1200, minimum=1)
        refs = claim["evidence"]
        if not isinstance(refs, list) or not 1 <= len(refs) <= 5:
            raise GenerationError("Every claim needs cited evidence.")
        for ref in refs:
            _object(ref, {"id", "supporting_quote"})
            if not isinstance(ref["id"], str) or ref["id"] not in by_id:
                raise GenerationError("A citation ID is outside the supplied evidence.")
            quote = ref["supporting_quote"]
            if (not isinstance(quote, str) or not 12 <= len(quote.strip()) <= 1600
                    or " ".join(quote.split()) not in " ".join(by_id[ref["id"]].text.split())):
                raise GenerationError("A supporting quote does not match its cited section.")
    return answer


def display_result(answer: dict, evidence: tuple[Evidence, ...], *, include_audit: bool = False) -> dict:
    """Project a validated answer to citation references; raw quotes require opt-in."""
    used = {ref["id"] for claim in answer["claims"] + answer["background"] for ref in claim["evidence"]}
    public_answer = deepcopy(answer)
    for field in ("claims", "background"):
        for statement in public_answer[field]:
            statement["evidence"] = [{"id": source_id} for source_id in
                                     dict.fromkeys(ref["id"] for ref in statement["evidence"])]
    result = {
        "answer": public_answer,
        "presentation_version": PRESENTATION_VERSION,
        "sources": [{"id": e.id, "section_id": e.section_id, "section_number": e.section_number,
                     "source": e.source, "page_spans": e.page_spans, "warnings": e.warnings}
                    | ({"provision_label": e.provision_label} if e.provision_label else {})
                    for e in evidence if e.id in used],
        "notice": "Legal information from the selected source snapshot, not definitive legal advice. "
                  "This is not a verified current-law compilation; corrections, amendments, "
                  "commencement notifications and supporting rules may be missing.",
        "validation": {"citation_ids_checked": True, "quotes_matched": True,
                       "claim_support_verified": False},
    }
    if include_audit:
        result["audit"] = {"answer": deepcopy(answer), "source_quotations_are_untrusted": True}
    return result
