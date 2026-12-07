"""Known source-scope exclusions; preserve archived records, fail closed for answers."""

from dataclasses import dataclass

from backend.retrieval.corpus import RetrievalError


@dataclass(frozen=True)
class SourceExclusion:
    document_id: str
    sha256: str
    reason: str


EXCLUSIONS = (
    SourceExclusion(
        "registration_1908",
        "bff4051a158d36bd25f7bb8d486dc98bc78d50257f4d17bc18c45a524f4917aa",
        "Registration snapshot contains Rajasthan-amendment wording but is labelled as a central source; jurisdiction review required.",
    ),
)


def exclusion_reason(document_id: str, checksum: str) -> str | None:
    for entry in EXCLUSIONS:
        # Block aliases of the known PDF, and replacements under the same ID until
        # reviewed explicitly. Merely renaming or re-hashing is not approval.
        if document_id == entry.document_id or checksum.lower() == entry.sha256:
            return entry.reason
    return None


def require_answer_source(document_id: str, checksum: str) -> None:
    if exclusion_reason(document_id, checksum):
        raise RetrievalError("Source excluded from answers pending jurisdiction review.")
