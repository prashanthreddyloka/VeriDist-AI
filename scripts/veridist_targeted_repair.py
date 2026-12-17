"""Exploratory paired single-guard repair diagnostic for VeriDist AI.
Run from repository root using its virtual environment. No hosted API calls.
"""
import argparse
import copy
import hashlib
import json
import random
import subprocess
import time
import urllib.request
from pathlib import Path

from veridist.benchmark import load_benchmark
from veridist.generation.candidate_schema import parse_candidate
from veridist.generation.prompt_builder import render_vocabulary, extract_definition
from veridist.refinement.trace_formatter import format_structured
from veridist.verification.evaluation import CandidateVerifier, training_configs, held_out_configs

MODEL = 'qwen2.5-coder:7b'
BASE = 'http://127.0.0.1:11434'
SOURCE = Path('results/diagnostics/mutex_guard_repair/mutex_original_candidate.json')
OUT = Path('results/diagnostics/mutex_targeted_repair_v1')
FAULT = 'dup1_reorder'
SEEDS = [20261214, 20261215, 20261216]


def save(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=str), encoding='utf-8')


def api(path, payload=None):
    data = None if payload is None else json.dumps(payload).encode('utf-8')
    request = urllib.request.Request(BASE + path, data=data, headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(request, timeout=600) as r:
        return json.load(r)


def options(base, benchmark):
    choices = []
    for rule in base['rules']:
        h = rule['handler']
        for guard in sorted(benchmark.handlers[h].guards):
            old = next((f for f in ('accept_guards', 'wait_guards') if guard in rule[f]), 'absent')
            for new in ('absent', 'accept_guards', 'wait_guards'):
                if new != old:
                    choices.append({'handler': h, 'guard': guard, 'from': old, 'to': new})
    return choices


def apply_edit(base, edit, protocol_id):
    candidate = copy.deepcopy(base)
    rule = next(r for r in candidate['rules'] if r['handler'] == edit['handler'])
    for f in ('accept_guards', 'wait_guards'):
        if edit['guard'] in rule[f]:
            rule[f].remove(edit['guard'])
    if edit['to'] != 'absent':
        rule[edit['to']].append(edit['guard'])
    candidate['protocol_id'] = protocol_id
    candidate['rationale'] = 'One guard-placement edit selected by local model.'
    return candidate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run', action='store_true', help='Validate every possible edit; no model or TLC calls.')
    args = parser.parse_args()
    b = load_benchmark('mutual_exclusion')
    base = json.loads(SOURCE.read_text(encoding='utf-8-sig'))
    parse_candidate(base, b)
    choices = options(base, b)
    for i, edit in enumerate(choices):
        parse_candidate(apply_edit(base, edit, f'dry-{i}'), b)
    print(f'{len(choices)} schema-valid one-guard edits available; six model calls planned.', flush=True)
    if args.dry_run:
        return
    if OUT.exists():
        raise SystemExit(f'{OUT} already exists; preserve it and use a new study ID for any repeat.')
    tags = api('/api/tags')
    models = [m for m in tags.get('models', []) if m.get('name') == MODEL or m.get('model') == MODEL]
    if not models:
        raise SystemExit(f'Local Ollama model {MODEL} not found.')
    git = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    OUT.mkdir(parents=True)
    save(OUT / 'manifest.json', {'model': MODEL, 'local_model_metadata': models,
        'git_head': git, 'git_status': subprocess.check_output(['git', 'status', '--porcelain'], text=True),
        'script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'source_sha256': hashlib.sha256(SOURCE.read_bytes()).hexdigest(), 'trusted_hashes': b.trusted_hashes(),
        'seeds': SEEDS, 'temperature': 0.7, 'num_predict': 128, 'num_ctx': 8192, 'fault_model': FAULT,
        'design': 'Same defective candidate; paired generic vs structured trace; one edit per call; exploratory.'})
    verifier = CandidateVerifier(b)
    training = training_configs(b, FAULT)
    original = verifier.verify(parse_candidate(base, b), training)
    save(OUT / 'starting_verification.json', original.to_dict(include_raw=True))
    failing = original.failing()
    run = failing.failing_run() if failing else None
    if original.outcome.value != 'DEADLOCK' or not run or not run.trace:
        raise SystemExit('Expected starting deadlock and trace were not reproduced; no model calls made.')
    trace = format_structured(run.trace, message_sources=b.raw.get('message_sources'))
    prop = original.violated_property or 'ProgressPossible'
    definition = extract_definition(b.properties_text, prop)
    public_candidate = {'benchmark': base['benchmark'], 'rules': base['rules']}
    common = ('Choose exactly one guard-placement change to repair the defective protocol. '
        'An accept guard that is false causes rejection/discard; when all accept guards hold but a wait guard is false, processing is deferred. '
        'Keep all other fields unchanged. Return only a JSON object containing the integer choice ID.\n'
        f'Fault model: {FAULT}\nRequirements:\n{b.requirements_text}\nVocabulary:\n{render_vocabulary(b)}\n'
        f'Candidate:\n{json.dumps(public_candidate)}\nVerification outcome: {original.outcome.value}\n'
        f'Violated property: {prop}\n{definition}\n')
    records = []
    candidates = {}
    for pair, seed in enumerate(SEEDS):
        shuffled = copy.deepcopy(choices)
        random.Random(seed).shuffle(shuffled)
        numbered = {i + 1: item for i, item in enumerate(shuffled)}
        order = ['generic', 'structured'] if pair % 2 == 0 else ['structured', 'generic']
        for arm in order:
            rid = f'pair{pair+1}_{arm}'
            prompt = common + '\nAvailable changes:\n' + json.dumps(numbered, indent=2)
            if arm == 'structured':
                prompt += '\nStructured counterexample:\n' + trace
            schema = {'type': 'object', 'properties': {'choice': {'type': 'integer', 'enum': list(numbered)}},
                      'required': ['choice'], 'additionalProperties': False}
            payload = {'model': MODEL, 'messages': [{'role': 'user', 'content': prompt}], 'stream': False,
                       'format': schema, 'options': {'seed': seed, 'temperature': 0.7, 'num_predict': 128, 'num_ctx': 8192}}
            save(OUT / f'{rid}_request.json', payload)
            print(f'Running {rid}', flush=True)
            record = {'run_id': rid, 'seed': seed, 'arm': arm}
            t0 = time.monotonic()
            try:
                response = api('/api/chat', payload)
                save(OUT / f'{rid}_response.json', response)
                record.update({'generation_seconds': time.monotonic()-t0,
                               'input_tokens': response.get('prompt_eval_count'), 'output_tokens': response.get('eval_count'),
                               'done_reason': response.get('done_reason')})
            except Exception as e:
                record.update({'outcome': 'INFRA_FAILURE', 'error': repr(e)})
            else:
                try:
                    answer = json.loads(response['message']['content'])
                    choice = answer['choice']
                    if set(answer) != {'choice'} or type(choice) is not int or choice not in numbered:
                        raise ValueError('Invalid choice object')
                    edit = numbered[choice]
                    data = apply_edit(base, edit, rid)
                    cand = parse_candidate(data, b)
                    save(OUT / f'{rid}_candidate.json', data)
                    record.update({'choice': choice, 'edit': edit, 'fingerprint': cand.fingerprint()})
                except Exception as e:
                    record.update({'outcome': 'SCHEMA_ERROR', 'error': repr(e)})
                else:
                    report = verifier.verify(cand, training)
                    save(OUT / f'{rid}_training.json', report.to_dict(include_raw=True))
                    record['outcome'] = report.outcome.value
                    if report.passed:
                        candidates[rid] = cand
            records.append(record)
            save(OUT / 'records.json', records)
            print(f'{rid}: {record["outcome"]}', flush=True)
    # Held-out verdicts are computed only after all selection decisions, never sent to the model.
    for record in records:
        rid = record['run_id']
        if rid in candidates:
            report = verifier.verify(candidates[rid], held_out_configs(b, FAULT), stop_on_failure=False)
            save(OUT / f'{rid}_held_out.json', report.to_dict(include_raw=True))
            record['held_out_pass'] = report.passed
            save(OUT / 'records.json', records)
    print('Study complete. Results:', OUT, flush=True)


if __name__ == '__main__':
    main()
