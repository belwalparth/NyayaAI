"""Phase-1 baseline instrumentation only. Never changes production selection or data.

Run inside the pinned production image with this worktree mounted at /recovery.
Only committed public synthetic fixtures are accepted. No interactive/user input.
"""

import argparse
from contextlib import ExitStack
from dataclasses import asdict
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from time import perf_counter
from unittest.mock import patch

import tiktoken

from backend.api.contracts import QuestionRequest, public_response
from backend.api.service import coverage
from backend.generation.answers import GenerationError, make_evidence
from backend.generation.openai_provider import OpenAIGenerator, OpenAISettings, prepare_openai_request
from backend.generation.spans import make_source_spans, SPAN_PROMPT_VERSION
from backend.retrieval import collections as pipeline
from backend.retrieval.database import connect_database, register_types
from backend.retrieval.embeddings import EmbeddingSpec, OpenAIEmbedder, token_counts
from backend.retrieval.search import require_ready, SearchResult
from backend.retrieval.source_scope import exclusion_reason
from scripts.verify_everyday import CASES


ROOT = Path('/recovery')
OUT = ROOT / 'data/reports/rag-recovery'
CACHE = ROOT / '.cache/rag-recovery'
ENC = tiktoken.get_encoding('cl100k_base')


def fingerprint(value: object) -> str:
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def save(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)


def label(parent: dict) -> str:
    return parent.get('provision_label') or f"Section {parent['section_number']}"


def parent_info(parent: dict) -> dict:
    return {'section_id': parent['section_id'], 'document': parent['source']['document_id'],
            'provision': label(parent), 'text_sha256': sha256(parent['text'].encode()).hexdigest()}


def fixtures() -> tuple[list[dict], dict[str, str]]:
    path = ROOT / 'data/evaluation/retrieval_strategies.json'
    legacy = json.loads(path.read_text(encoding='utf-8'))['cases']
    cases = [{'suite': 'cross_domain_10', 'id': c['id'], 'question': c['question'], 'topic': 'auto',
              'targets': {k: [{'document': d, 'provision': p, 'prefix': False} for d, p in v]
                          for k, v in c['targets'].items()},
              'annotation_limits': c['unresolved']} for c in legacy]
    cases += [{'suite': 'everyday_14', 'id': i, 'question': q, 'topic': topic,
               'targets': {'candidate': [{'document': d, 'provision': p, 'prefix': True}]},
               'annotation_limits': ['Original suite uses document/provision-prefix candidate inclusion, not legal correctness.']}
              for i, topic, q, d, p in CASES]
    return cases, {'cross_domain_10': sha256(path.read_bytes()).hexdigest(),
                   'everyday_14': fingerprint(CASES)}


def target_matches(target: dict, parent: dict) -> bool:
    provision = label(parent)
    return parent['source']['document_id'] == target['document'] and (
        provision.startswith(target['provision']) if target['prefix'] else provision == target['provision'])


def preflight(groups, connection, cases, hashes):
    corpora = {c.corpus_id: c for g in groups for c in g.corpora}
    spec = EmbeddingSpec()
    require_ready(connection, list(corpora), spec)
    parents = {p.section_id: json.loads(json.dumps(asdict(p))) for c in corpora.values() for p in c.sections}
    stored = {i: record for i, record in connection.execute(
        'SELECT section_id,record FROM sections WHERE corpus_id=ANY(%s)', (list(corpora),)).fetchall()}
    if fingerprint(parents) != fingerprint(stored):
        raise ValueError('Pinned and stored parent records differ; no paid calls permitted.')
    expected_chunks = {c.chunk_id: json.loads(json.dumps(asdict(c))) for corpus in corpora.values() for c in corpus.chunks}
    stored_chunks = {i: record for i, record in connection.execute(
        'SELECT chunk_id,record FROM chunks WHERE corpus_id=ANY(%s)', (list(corpora),)).fetchall()}
    if fingerprint(expected_chunks) != fingerprint(stored_chunks):
        raise ValueError('Pinned and stored chunk records differ; no paid calls permitted.')
    release_env = os.environ.pop('API_CORPUS_RELEASE', None)
    local_env = os.environ.get('API_ENABLE_LOCAL_CORPUS')
    os.environ['API_ENABLE_LOCAL_CORPUS'] = '1'
    try:
        local = pipeline.reviewed_collections()
        local_ids = {c.corpus_id for g in local for c in g.corpora}
    finally:
        if release_env is not None:
            os.environ['API_CORPUS_RELEASE'] = release_env
        if local_env is None:
            os.environ.pop('API_ENABLE_LOCAL_CORPUS', None)
        else:
            os.environ['API_ENABLE_LOCAL_CORPUS'] = local_env
    remote_file = ROOT / 'data/reports/rag-recovery-public-coverage.json'
    remote = json.loads(remote_file.read_text(encoding='utf-8-sig'))['coverage'] if remote_file.exists() else None
    current = coverage()
    corpus_metadata_match = (fingerprint(remote['documents']) == fingerprint(current['documents'])) if remote else None
    release = json.loads(Path('data/release.json').read_text())
    model_counts = connection.execute('SELECT e.provider,e.model,e.dimensions,count(*) FROM embeddings e '
        'JOIN chunks c USING(chunk_id) WHERE c.corpus_id=ANY(%s) GROUP BY 1,2,3', (list(corpora),)).fetchall()
    report = {'date': datetime.now(timezone.utc).isoformat(), 'phase': 1, 'production_release': release['release'],
              'corpus_ids': sorted(corpora), 'release_manifest_sha256': sha256(Path('data/release.json').read_bytes()).hexdigest(),
              'snapshots': len(corpora), 'parents': len(parents), 'chunks': len(expected_chunks),
              'stored_parent_records_match': True, 'stored_chunk_records_match': True,
              'parent_records_sha256': fingerprint(parents), 'chunk_records_sha256': fingerprint(expected_chunks),
              'local_preview_matches_production_image_ids': local_ids == set(corpora),
              'public_production_document_metadata_match': corpus_metadata_match,
              'embedding_configurations': [list(r) for r in model_counts], 'generation_model': OpenAISettings().model,
              'output_tokens_cap_per_request': 900, 'generation_timeout_seconds': 45,
              'prompt_version': SPAN_PROMPT_VERSION, 'fixture_hashes': hashes,
              'query_embedding_tokens_preflight': sum(token_counts([c['question'] for c in cases], spec)),
              'case_count': len(cases), 'paid_calls': 0,
              'database_read_only': connection.execute('SHOW default_transaction_read_only').fetchone()[0],
              'policy': 'No production mutations, no query rewrite/decomposition, no additional context heuristics; Phase 2 not run.'}
    save(OUT / 'preflight.json', report)
    return parents, corpora, report


def stage_targets(case: dict, stages: dict, all_parents: dict, ranks: dict | None = None) -> dict:
    result = {}
    for group, alternatives in case['targets'].items():
        stage_values = {stage: [p['section_id'] for p in parents if any(target_matches(t, p) for t in alternatives)]
                        for stage, parents in stages.items()}
        eligible = [p for p in all_parents.values() if any(target_matches(t, p) for t in alternatives)]
        if not eligible:
            reason = 'policy_excluded_target' if any(exclusion_reason(t['document'], '') for t in alternatives) else 'target_absent_from_active_corpus'
        else:
            reason = 'retained_in_generation_input'
            for stage in ['candidate_top20', 'final_top5', 'parent_dedup', 'consumer_expansion', 'context_expansion', 'generation_evidence', 'source_spans']:
                if not stage_values.get(stage):
                    reason = stage + '_target_missing'
                    break
        result[group] = {'alternatives': alternatives, 'eligible_target_ids': [p['section_id'] for p in eligible],
                         'stage_presence': stage_values, 'first_loss': reason,
                         'broad_exact_parent_ranks': {p['section_id']: ranks.get(p['section_id']) for p in eligible} if ranks else None}
    return result


def retrieve(cases, groups, connection, parents, corpora, hashes):
    spec = EmbeddingSpec()
    client = OpenAIEmbedder(os.environ['OPENAI_API_KEY'])
    report = {'phase': 1, 'fixture_hashes': hashes, 'query_embedding_requests': 0,
              'query_embedding_tokens': 0, 'generation_requests': 0, 'cases': []}
    original_retrieve = pipeline.retrieve_question
    original_expand = pipeline.expand_collection_context
    original_support = pipeline.add_supporting_context
    try:
        for case in cases:
            row = {k: case[k] for k in ['suite', 'id', 'topic', 'annotation_limits']}
            row['question_sha256'] = sha256(case['question'].encode()).hexdigest()
            vectors = []
            stages = {}
            times = {}

            class Recorder:
                def embed(self, texts, requested_spec):
                    started = perf_counter()
                    value = client.embed(texts, requested_spec)
                    times['embedding_seconds'] = perf_counter() - started
                    vectors.extend(value)
                    report['query_embedding_requests'] += len(texts)
                    report['query_embedding_tokens'] += sum(token_counts(texts, spec))
                    return value

            def capture_retrieve(*args, **kwargs):
                started = perf_counter()
                value = original_retrieve(*args, **kwargs)
                times['retrieve_including_embedding_seconds'] = perf_counter() - started
                stages['candidate_top20'] = value.parent_sections
                row['candidates'] = [{'rank': i, 'chunk_id': m.chunk['chunk_id'], 'similarity': m.similarity,
                                      **parent_info(parents[m.chunk['parent_section_id']])}
                                     for i, m in enumerate(value.matches, 1)]
                return value

            def capture_support(value, available):
                stages['consumer_expansion'] = value.parent_sections
                return original_support(value, available)

            def capture_expand(value, *args):
                stages['final_top5'] = tuple(parents[m.chunk['parent_section_id']] for m in value.matches)
                stages['parent_dedup'] = value.parent_sections
                row['selected_chunks'] = [m.chunk['chunk_id'] for m in value.matches]
                started = perf_counter()
                expanded = original_expand(value, *args)
                times['expansion_seconds'] = perf_counter() - started
                stages['context_expansion'] = expanded.parent_sections
                return expanded

            started = perf_counter()
            try:
                with ExitStack() as stack:
                    stack.enter_context(patch.object(pipeline, 'retrieve_question', capture_retrieve))
                    stack.enter_context(patch.object(pipeline, 'expand_collection_context', capture_expand))
                    stack.enter_context(patch.object(pipeline, 'add_supporting_context', capture_support))
                    selected = pipeline.select_collections(case['topic'], groups)
                    result = pipeline.search_collections(case['question'], connection, groups, spec, Recorder(),
                        preferred=selected if case['topic'] != 'auto' else ())
                evidence = make_evidence(result)
                stages['generation_evidence'] = tuple(parents[e.section_id] for e in evidence)
                spans = make_source_spans(evidence)
                span_parent_ids = {s.section_id for s in spans}
                stages['source_spans'] = tuple(p for p in stages['generation_evidence'] if p['section_id'] in span_parent_ids)
                row['evidence'] = [{'evidence_id': e.id, **parent_info(parents[e.section_id])} for e in evidence]
                row['source_span_count'] = len(spans)
                row['evidence_characters'] = sum(len(e.text) for e in evidence)
                try:
                    payload = prepare_openai_request(case['question'], evidence, OpenAISettings(timeout_seconds=45))
                    row['generation_input_fits'] = True
                    row['generation_input_tokens_estimate'] = len(ENC.encode(json.dumps(payload, ensure_ascii=False))) + 128
                except GenerationError as exc:
                    row['generation_input_fits'] = False
                    row['preparation_error'] = str(exc)
                # Broad ranking only records loss positions. It does not change selected evidence.
                broad = connection.execute('SELECT c.parent_section_id FROM embeddings e JOIN chunks c USING(chunk_id) '
                    'WHERE c.corpus_id=ANY(%s) AND e.provider=%s AND e.model=%s AND e.dimensions=%s '
                    'ORDER BY e.embedding <=> %s::vector,c.chunk_id',
                    (list(corpora), spec.provider, spec.model, spec.dimensions, json.dumps(vectors[0]))).fetchall()
                ranks = {}
                for i, (parent_id,) in enumerate(broad, 1):
                    ranks.setdefault(parent_id, i)
                row['targets'] = stage_targets(case, stages, parents, ranks)
                row['stages'] = {k: [parent_info(p) for p in v] for k, v in stages.items()}
                row['warnings'] = list(result.warnings)
                row['duplicate_slots_in_final_five'] = 5 - len(stages['parent_dedup'])
                save(CACHE / f"{case['suite']}-{case['id']}.json", {'case_fingerprint': fingerprint(case),
                    'parents_fingerprint': fingerprint(parents), 'result': {'corpus_ids': list(result.corpus_ids),
                    'parent_sections': result.parent_sections, 'warnings': list(result.warnings)}})
            except Exception as exc:
                row['error_type'] = type(exc).__name__
                row['error_details_suppressed'] = True
            times['retrieval_trace_seconds'] = perf_counter() - started
            row['timing'] = times
            report['cases'].append(row)
            save(OUT / 'baseline-retrieval.json', report)
            print(json.dumps({'case': case['suite'] + '/' + case['id'], 'error': row.get('error_type'),
                              'targets': {k: v['first_loss'] for k, v in row.get('targets', {}).items()}}), flush=True)
    finally:
        client.client.close()


def generate(cases: list[dict], parents: dict, max_input_tokens: int) -> None:
    report_path = OUT / 'baseline-generation.json'
    if report_path.exists():
        raise ValueError('Generation report already exists; no implicit paid rerun.')
    retrieval = json.loads((OUT / 'baseline-retrieval.json').read_text())
    report = {'phase': 1, 'generation_model': OpenAISettings().model, 'generation_requests_attempted': 0,
              'input_token_budget_estimate': max_input_tokens, 'input_tokens': 0, 'output_tokens': 0,
              'cases': [], 'no_automatic_retries': True}
    estimated_spent = 0
    for case, traced in zip(cases, retrieval['cases'], strict=True):
        row = {'suite': case['suite'], 'id': case['id']}
        if traced.get('error_type') or not traced.get('generation_input_fits'):
            row['skipped'] = 'retrieval_or_input_preparation_failed'
            report['cases'].append(row)
            continue
        cached = json.loads((CACHE / f"{case['suite']}-{case['id']}.json").read_text())
        if cached['case_fingerprint'] != fingerprint(case) or cached['parents_fingerprint'] != fingerprint(parents):
            raise ValueError('Cached baseline provenance differs; refusing generation.')
        result = SearchResult(tuple(cached['result']['corpus_ids']), 'openai', EmbeddingSpec().model, (),
                              tuple(cached['result']['parent_sections']), tuple(cached['result']['warnings']))
        evidence = make_evidence(result)
        estimate = traced['generation_input_tokens_estimate']
        if estimated_spent + estimate > max_input_tokens:
            row['skipped'] = 'preflight_input_budget_exceeded'
            report['cases'].append(row)
            continue
        estimated_spent += estimate
        generator = OpenAIGenerator(OpenAISettings(timeout_seconds=45), os.environ['OPENAI_API_KEY'], capture_rejected_output=True)
        raw_summary = {}
        original_create = generator.client.responses.create

        def observe_response(**kwargs):
            response = original_create(**kwargs)
            raw_summary['provider_status'] = response.status
            if response.output_text:
                try:
                    raw = json.loads(response.output_text)
                    raw_summary.update({'answer_status_before_validation': raw.get('status'),
                        'claim_count_before_validation': len(raw.get('claims', [])),
                        'background_count_before_validation': len(raw.get('background', []))})
                except (ValueError, TypeError):
                    raw_summary['invalid_json'] = True
            return response

        generator.client.responses.create = observe_response
        started = perf_counter()
        report['generation_requests_attempted'] += 1
        try:
            response = generator.generate(QuestionRequest(question=case['question'], topic=case['topic']).generation_question(), evidence)
            public = public_response(response)
            cited_parents = {s['section_id'] for s in response['sources']}
            row.update({'status': response['answer']['status'], 'answer': public.answer.model_dump(),
                        'public_sources': [s.model_dump() for s in public.sources], 'validation': response['validation'],
                        'model_returned': response['model'], 'citation_spans': response['citation_spans'],
                        'projection_preserves_claims_and_background': public.answer.model_dump()['claims'] == response['answer']['claims']
                            and public.answer.model_dump()['background'] == response['answer']['background'],
                        'target_citations': {k: any(i in cited_parents for i in v['eligible_target_ids'])
                                             for k, v in traced['targets'].items()}})
        except Exception as exc:
            row['error_type'] = type(exc).__name__
            row['validation_failure'] = isinstance(exc, GenerationError) and generator.last_rejected_output is not None
            if isinstance(exc, GenerationError):
                row['generation_error'] = str(exc)
            # Only synthetic benchmark outputs are involved; no provider error text is persisted.
        finally:
            row['seconds'] = perf_counter() - started
            row['raw_response_summary'] = raw_summary
            row['usage'] = generator.last_usage
            if generator.last_usage:
                report['input_tokens'] += generator.last_usage.get('input_tokens', 0)
                report['output_tokens'] += generator.last_usage.get('output_tokens', 0)
            generator.client.close()
        report['cases'].append(row)
        save(report_path, report)
        print(json.dumps({'case': case['suite'] + '/' + case['id'], 'status': row.get('status'),
                          'error': row.get('error_type'), 'seconds': round(row['seconds'], 3)}), flush=True)
    save(report_path, report)


def main() -> None:
    global OUT, CACHE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['preflight', 'retrieve', 'generate'])
    parser.add_argument('--max-input-tokens', type=int, default=300000)
    parser.add_argument('--run-label', help='New isolated subdirectory; use the same label for all modes. Existing reports are never replaced.')
    args = parser.parse_args()
    if args.run_label:
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', args.run_label):
            parser.error('Use a short letters/digits/dash/underscore run label.')
        OUT = OUT / args.run_label
        CACHE = CACHE / args.run_label
    groups = pipeline.reviewed_collections()
    cases, hashes = fixtures()
    with connect_database(os.environ['DATABASE_URL']) as connection:
        connection.execute('SET default_transaction_read_only=on')
        register_types(connection)
        parents, corpora, report = preflight(groups, connection, cases, hashes)
        if args.mode == 'preflight':
            print(json.dumps({k: report[k] for k in ['snapshots', 'parents', 'chunks', 'stored_parent_records_match',
                'stored_chunk_records_match', 'local_preview_matches_production_image_ids',
                'public_production_document_metadata_match', 'embedding_configurations', 'case_count',
                'query_embedding_tokens_preflight', 'database_read_only']}), flush=True)
        elif args.mode == 'retrieve':
            if (OUT / 'baseline-retrieval.json').exists():
                raise ValueError('Retrieval report exists; no implicit paid rerun.')
            retrieve(cases, groups, connection, parents, corpora, hashes)
        else:
            generate(cases, parents, args.max_input_tokens)


if __name__ == '__main__':
    main()
