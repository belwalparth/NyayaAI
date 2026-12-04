from dataclasses import replace
import json
from pathlib import Path

import pytest

from backend.ingestion.chunking import ChunkingError, load_pages
from backend.ingestion.motor import (
    AMENDMENT_LABELS, BASE_LABELS, Boundary, amendment_links, build_motor_units,
)
from backend.ingestion.extraction import write_pages
from backend.tests.test_chunking import INPUT_HASH, make_pages


def run(pages, boundaries, labels=("1", "2A"), **overrides):
    options = dict(expected_pages=len(pages), source_sha256=pages[0].source.sha256,
                   boundaries=tuple(boundaries), expected_labels=labels,
                   end_page=len(pages), end_offset=len(pages[-1].cleaned_text))
    options.update(overrides)
    return build_motor_units(pages, INPUT_HASH, **options)


def fixture():
    pages = make_pages("Contents\n1. Title\n2A. Extra\nBODY\n1. Title. A duty except as follows.\n"
                       "1. Footnote about an amendment.\n",
                       "continued qualification.\n2[2A. Extra. A separate provision.\n")
    bounds = [Boundary("1", 1, pages[0].cleaned_text.index("1. Title. A"), "1. Title. A duty"),
              Boundary("2A", 2, pages[1].cleaned_text.index("2[2A."), "2[2A. Extra. A")]
    return pages, bounds


def test_serialized_page_checksums_do_not_depend_on_platform_newlines(tmp_path):
    pages, _ = fixture()
    path = tmp_path / "pages.jsonl"
    write_pages(pages, path)
    assert b"\r\n" not in path.read_bytes()
    assert load_pages(path)[0] == pages


def test_lettered_sections_toc_footnotes_and_cross_page_provisos_are_lossless():
    pages, bounds = fixture()
    units = run(pages, bounds)
    assert [u.provision_label for u in units] == [None, "1", "2A"]
    assert units[0].kind == "front_matter"
    assert "Footnote" in units[1].text and "continued qualification" in units[1].text
    assert not any(u.approved_for_retrieval for u in units)
    assert "".join(u.text for u in units) == "".join(p.cleaned_text for p in pages)
    for unit in units:
        assert "".join(pages[s.page_number - 1].cleaned_text[s.start_char:s.end_char]
                       for s in unit.page_spans) == unit.text


@pytest.mark.parametrize("change", ["source", "anchor", "missing", "order", "offset", "end"])
def test_changed_or_incomplete_boundary_profile_fails_closed(change):
    pages, bounds = fixture()
    options = {}
    if change == "source": options["source_sha256"] = "f" * 64
    if change == "anchor": bounds[0] = replace(bounds[0], anchor="1. Wrong title.")
    if change == "missing": bounds.pop()
    if change == "order": bounds.reverse()
    if change == "offset": bounds[0] = replace(bounds[0], offset=-1)
    if change == "end": options.update(end_page=1, end_offset=0)
    with pytest.raises(ChunkingError):
        run(pages, bounds, **options)


@pytest.fixture(scope="module")
def actual():
    profile = json.loads(Path("data/processed/motor_vehicles.boundary-profile.json").read_text(encoding="utf-8"))
    result = []
    for entry, labels in zip(profile["documents"], [BASE_LABELS, AMENDMENT_LABELS]):
        pages, h = load_pages(Path("data/processed") / entry["pages_file"])
        assert h == entry["pages_sha256"]
        units = build_motor_units(pages, h, expected_pages=entry["expected_pages"],
            source_sha256=entry["source_sha256"], boundaries=tuple(Boundary(**b) for b in entry["boundaries"]),
            expected_labels=labels, end_page=entry["end_page"], end_offset=entry["end_offset"])
        result.append((pages, units))
    return result


def test_actual_documents_preserve_every_character_and_separate_back_matter(actual):
    for pages, units in actual:
        assert "".join(u.text for u in units) == "".join(p.cleaned_text for p in pages)
        assert units[0].kind == "front_matter" and units[-1].kind == "back_matter"
        for u in units:
            assert "".join(pages[s.page_number - 1].cleaned_text[s.start_char:s.end_char]
                           for s in u.page_spans) == u.text
    base = {u.provision_label: u for u in actual[0][1] if u.kind == "section"}
    assert len(base) == 223
    assert base["1"].page_spans[0].page_number == 8
    assert base["2A"].text.startswith("2[2A. e-cart")
    assert base["163A"].text.startswith("1[163A. Special provisions")
    assert "THE SECOND SCHEDULE" not in base["217A"].text


def test_actual_amendment_maps_own_numbering_not_quoted_or_marginal_sections(actual):
    units = actual[1][1]
    links = {l.amendment_section: l for l in amendment_links(units)}
    assert len(links) == 93
    assert links["63"].targets == ("181",)
    assert links["73"].operation == "omit" and links["73"].targets == ("191",)
    assert links["50"].target_kind == "chapter" and links["50"].targets == ("X",)
    assert links["51"].targets == ("XI",) and links["51"].new_labels == ("164A", "164B")
    assert links["65"].targets == ("182A",) and links["65"].new_labels == ("182A", "182B")
    assert links["77"].targets == ("193",)
    assert links["90"].new_labels == ("211A",)  # Nearby marginal 210D is not inserted here.
    assert links["93"].target_kind == "schedule"
    assert all(l.effective_from is None and not l.approved_for_retrieval for l in links.values())
    chapter = next(u for u in units if u.provision_label == "51")
    assert "145." in chapter.text and "164B." in chapter.text


def test_incomplete_amendment_and_unrecognised_instruction_are_rejected(actual):
    units = actual[1][1]
    with pytest.raises(ChunkingError): amendment_links(units[:-2])
    altered = tuple(replace(u, text="2. Unknown action. This needs review.")
                    if u.provision_label == "2" else u for u in units)
    with pytest.raises(ChunkingError): amendment_links(altered)


def test_preparation_preserves_source_reviews_when_refreshing_parsing(tmp_path, monkeypatch):
    from scripts import prepare_motor

    original_root = prepare_motor.ROOT
    for path in original_root.glob("motor_vehicles*.pages.jsonl"):
        (tmp_path / path.name).write_bytes(path.read_bytes())
    saved = json.loads(prepare_motor.REVIEW.read_text(encoding="utf-8"))
    saved["provision_parsing"] = {"stale": True}
    report = tmp_path / "review.json"
    report.write_text(json.dumps(saved), encoding="utf-8")
    monkeypatch.setattr(prepare_motor, "ROOT", tmp_path)
    monkeypatch.setattr(prepare_motor, "REVIEW", report)
    result = prepare_motor.prepare()
    refreshed = json.loads(report.read_text(encoding="utf-8"))
    assert refreshed["source_preparation"] == saved["source_preparation"]
    assert refreshed["source_currency"] == saved["source_currency"]
    assert refreshed["provision_parsing"] == result
    assert result["amendment_links"] == 93
