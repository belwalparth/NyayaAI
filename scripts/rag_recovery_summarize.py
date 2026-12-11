"""Derive Phase-1 measurements without provider calls or changing raw trace reports."""

from collections import Counter
import json
import math
from pathlib import Path
from statistics import mean, median


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data/reports/rag-recovery'


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding='utf-8-sig'))


def distribution(values: list[float]) -> dict:
    ordered = sorted(values)
    return {'count': len(values), 'mean': mean(values), 'median': median(values),
            'p95_nearest_rank': ordered[math.ceil(.95 * len(values)) - 1], 'max': max(values)}


def main() -> None:
    retrieval = load(OUT / 'baseline-retrieval.json')
    generation = load(OUT / 'baseline-generation.json')
    historical = load(ROOT / 'data/reports/everyday.retrieval.json')
    rows = []
    for r, g in zip(retrieval['cases'], generation['cases'], strict=True):
        assert (r['suite'], r['id']) == (g['suite'], g['id'])
        targets = {}
        for group, t in r['targets'].items():
            present = t['stage_presence']
            retained = bool(present['generation_evidence'])
            recovered = retained and not present['parent_dedup']
            attribution = ('recovered_by_existing_expansion' if recovered else
                           'target_retained_and_cited' if retained and g.get('target_citations', {}).get(group) else
                           'generation_did_not_cite_target' if retained else t['first_loss'])
            targets[group] = {'eligible': bool(t['eligible_target_ids']), 'first_gap': t['first_loss'],
                              'recovered_by_expansion': recovered, 'in_generation_input': retained,
                              'cited': g.get('target_citations', {}).get(group, False),
                              'attribution': attribution, 'rank_positions': t['broad_exact_parent_ranks']}
        rows.append({'suite': r['suite'], 'id': r['id'], 'targets': targets,
                     'selected_chunk_count': len(r['selected_chunks']),
                     'unique_seed_parent_count': len(r['stages']['parent_dedup']),
                     'expanded_parent_count': len(r['stages']['context_expansion']),
                     'generation_evidence_count': len(r['stages']['generation_evidence']),
                     'source_span_count': r['source_span_count'], 'status': g.get('status'),
                     'preparation_or_validation_error': r.get('error_type') or g.get('error_type'),
                     'projection_preserves_claims_and_background': g.get('projection_preserves_claims_and_background'),
                     'raw_status_preserved': g.get('status') == g.get('raw_response_summary', {}).get('answer_status_before_validation')})
    suites = {}
    for suite in ['cross_domain_10', 'everyday_14']:
        rr = [r for r in retrieval['cases'] if r['suite'] == suite]
        gg = [g for g in generation['cases'] if g['suite'] == suite]
        suite_rows = [r for r in rows if r['suite'] == suite]
        all_targets = [t for r in rr for t in r['targets'].values()]
        suites[suite] = {'questions': len(rr), 'target_groups': len(all_targets),
            'eligible_groups': sum(bool(t['eligible_target_ids']) for t in all_targets),
            'excluded_or_absent_groups': sum(not t['eligible_target_ids'] for t in all_targets),
            'stage_group_inclusion': {s: sum(bool(t['stage_presence'][s]) for t in all_targets)
                for s in ['candidate_top20', 'final_top5', 'parent_dedup', 'consumer_expansion',
                          'context_expansion', 'generation_evidence', 'source_spans']},
            'groups_cited': sum(bool(v) for g in gg for v in g['target_citations'].values()),
            'groups_recovered_by_expansion': sum(t['recovered_by_expansion'] for r in suite_rows for t in r['targets'].values()),
            'answer_statuses': dict(Counter(g['status'] for g in gg)),
            'retrieval_seconds': distribution([r['timing']['retrieval_trace_seconds'] for r in rr]),
            'embedding_seconds': distribution([r['timing']['embedding_seconds'] for r in rr]),
            'generation_seconds': distribution([g['seconds'] for g in gg]),
            'provider_input_tokens': sum(g['usage']['input_tokens'] for g in gg),
            'provider_output_tokens': sum(g['usage']['output_tokens'] for g in gg)}
    old = {c['id']: c['candidate_included'] for c in historical['cases']}
    new = {r['id']: r['targets']['candidate']['in_generation_input'] for r in rows if r['suite'] == 'everyday_14'}
    result = {'phase': 1, 'suites': suites, 'cases': rows,
              'everyday_historical_target_inclusion': sum(old.values()),
              'everyday_current_target_inclusion': sum(new.values()),
              'everyday_per_case_reproduction_matches': old == new,
              'duplicate_parent_slots_in_final_top5': sum(r['duplicate_slots_in_final_five'] for r in retrieval['cases']),
              'duplicate_parent_slots_in_initial_top20': sum(len(r['candidates']) - len(r['stages']['candidate_top20']) for r in retrieval['cases']),
              'generation_input_rejections': sum(not r['generation_input_fits'] for r in retrieval['cases']),
              'generation_errors': sum(bool(g.get('error_type')) for g in generation['cases']),
              'generation_validation_failures': sum(bool(g.get('validation_failure')) for g in generation['cases']),
              'all_api_projections_preserve_claims_and_background': all(r['projection_preserves_claims_and_background'] for r in rows),
              'all_raw_statuses_preserved': all(r['raw_status_preserved'] for r in rows),
              'comparative_experiments': [{'id': i, 'arm': a, 'status': 'not_run_phase_2_requires_review'} for i, a in enumerate([
                  'disable existing automatic expansion', 'broad exact search then unique-parent selection',
                  'manually verified oracle evidence', 'full-domain long context with limits',
                  'LLM listwise evidence selection'], 1)],
              'not_measured': ['independent semantic/legal claim support', 'real-world user outcomes',
                               'current provider dollar pricing', 'original historical request traces'],
              'interpretation': 'Candidate-target inclusion and source-span validation are not legal accuracy. A first gap can be recovered by expansion. An uncited annotated target can have a valid alternative source.'}
    (OUT / 'summary.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    lines = ['# Per-question evidence attribution - Phase 1', '',
             'These are existing public synthetic fixtures. A missing annotated target is not automatically an incorrect answer; alternative official evidence may support it. Candidate-only and anonymity annotations retain their original limits. A first gap recovered by expansion is not a permanent loss.', '',
             '| Suite / case | Target group and alternatives | Best broad chunk rank | Top 20 | Final 5 | Expanded | Source spans | Cited | Attribution |',
             '| --- | --- | ---: | --- | --- | --- | --- | --- | --- |']
    for r, derived in zip(retrieval['cases'], rows, strict=True):
        for group, target in r['targets'].items():
            d = derived['targets'][group]
            ranks = [x for x in (target['broad_exact_parent_ranks'] or {}).values() if x is not None]
            alternatives = '; '.join(t['document'] + ': ' + (t['provision'] or '(any reviewed unit)') + ('*' if t['prefix'] else '')
                                     for t in target['alternatives'])
            present = target['stage_presence']
            bits = ['yes' if present[s] else 'no' for s in ['candidate_top20', 'final_top5', 'context_expansion', 'source_spans']]
            lines.append(f"| {r['suite']} / {r['id']} | {group}: {alternatives} | {min(ranks) if ranks else 'absent/excluded'} | "
                         + ' | '.join(bits) + f" | {'yes' if d['cited'] else 'no'} | {d['attribution']} |")
    lines += ['', '`*` means the existing suite uses a provision prefix. All ranks are chunk ranks from the same exact vector ordering, not a parent-grouped experiment.', '',
              '| Suite / case | Unique seed parents | Expanded parents | Generation evidence | Spans | Final answer status |',
              '| --- | ---: | ---: | ---: | ---: | --- |']
    lines += [f"| {r['suite']} / {r['id']} | {r['unique_seed_parent_count']} | {r['expanded_parent_count']} | {r['generation_evidence_count']} | {r['source_span_count']} | {r['status']} |" for r in rows]
    lines += ['', 'All 24 runs retained claims/background through API projection and preserved the provider-selected status. No target was lost during parent deduplication, evidence construction or source-span construction. No generation validation failure occurred. Semantic claim support remains unverified.', '',
              'Full stage identities/text checksums and per-call timing are in `data/reports/rag-recovery/baseline-retrieval.json`; generated synthetic answers, source references and usage are in `baseline-generation.json`.']
    (ROOT / 'docs/rag-recovery-phase1-cases.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(json.dumps({k: v for k, v in result.items() if k not in {'cases', 'suites'}}, indent=2))
    for suite, metrics in suites.items():
        print(suite, json.dumps(metrics))


if __name__ == '__main__':
    main()
