"""Zero-call integrity checks for the saved synthetic Phase-1 diagnostic artifacts."""

import json
from pathlib import Path

from backend.generation.answers import make_evidence
from backend.generation.spans import make_source_spans, prepare_span_input
from backend.retrieval.search import SearchResult


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data/reports/rag-recovery'


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding='utf-8-sig'))


def main() -> None:
    retrieval = load(OUT / 'baseline-retrieval.json')
    generation = load(OUT / 'baseline-generation.json')
    assert len(retrieval['cases']) == len(generation['cases']) == 24
    assert retrieval['query_embedding_requests'] == 24
    assert retrieval['query_embedding_tokens'] == 421
    assert generation['generation_requests_attempted'] == 24
    totals = {k: 0 for k in ['input_tokens', 'output_tokens']}
    expanded_warnings = []
    for r, g in zip(retrieval['cases'], generation['cases'], strict=True):
        assert (r['suite'], r['id']) == (g['suite'], g['id'])
        cached = load(ROOT / '.cache/rag-recovery' / f"{r['suite']}-{r['id']}.json")['result']
        result = SearchResult(tuple(cached['corpus_ids']), 'openai', 'text-embedding-3-small', (),
                              tuple(cached['parent_sections']), tuple(cached['warnings']))
        evidence = make_evidence(result)
        spans = make_source_spans(evidence)
        messages, _ = prepare_span_input('Synthetic validation input; no request is sent.', evidence)
        records = json.loads(messages[1]['content'])['evidence']
        for item, record in zip(evidence, records, strict=True):
            own = [s for s in spans if s.evidence_id == item.id]
            assert own[0].start_char == 0 and own[-1].end_char == len(item.text)
            assert all(a.end_char == b.start_char for a, b in zip(own, own[1:]))
            assert ''.join(s.text for s in own) == item.text
            assert ''.join(s['text'] for s in record['passages']) == item.text
        all_spans = {s.id: s for s in spans}
        assert all(c['span_id'] in all_spans for c in g['citation_spans'])
        assert g['raw_response_summary']['answer_status_before_validation'] == g['status']
        assert g['projection_preserves_claims_and_background']
        assert g['usage']['output_tokens'] < 900
        for key in totals:
            totals[key] += g['usage'][key]
        assert set(r['selected_chunks']) <= {c['chunk_id'] for c in r['candidates']}
        assert {p['section_id'] for p in r['stages']['parent_dedup']} <= {
            p['section_id'] for p in r['stages']['context_expansion']}
        expanded_warnings += [w for w in r['warnings'] if 'budget' in w]
    assert totals == {k: generation[k] for k in totals}
    public = load(OUT / 'production-browser.json')
    assert public['trace']['http_status'] == 200 and public['trace']['history_messages'] == 0
    assert public['trace']['saveHistory'] is False
    assert public['trace']['result']['answer']['claims'][0]['text'] in public['rendered']
    report = {'cases_validated': 24, 'full_parent_text_preserved_in_spans_and_request': True,
              'all_used_span_ids_known': True, 'all_provider_statuses_preserved': True,
              'no_projection_claim_background_loss': True, 'provider_token_totals_verified': totals,
              'no_seed_parent_removed_by_expansion': True, 'context_budget_warnings': expanded_warnings,
              'production_browser_claim_render_verified': True, 'paid_calls': 0,
              'semantic_claim_support_verified': False}
    (OUT / 'artifact-validation.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report))


if __name__ == '__main__':
    main()
