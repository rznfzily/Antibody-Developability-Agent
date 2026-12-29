"""Setup 2, Claude without tools: sequences in, a 0-100 risk score for each assay out."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from antibody_agent.evaluation.assays import ASSAYS
from antibody_agent.claude_client import Log, call, quiet, read_reply, save_reply

lines = [
    'You are an expert in therapeutic antibody developability.',
    '',
    'You are given the variable heavy chain (VH) and variable light chain (VL) amino acid sequences of one antibody. You are given nothing else: no name, no constant region and no measurements.',
    '',
    'For each of the ten assays below, give a risk score from 0 to 100 for how likely this antibody is to be among the worst 10% of clinical-stage antibodies on that assay. 100 means very likely to be among the worst, 0 means very unlikely.',
    '',
    'The assays:',
]
for _key, (_name, _meaning) in ASSAYS.items():
    lines.append(f'- {_key}: {_name}. {_meaning}')
lines += [
    '',
    'Rules:',
    '- Use only what the two sequences can tell you. Do not try to recognise a known antibody from memory.',
    '- Give a risk_score for every assay, even when the sequences say little about it. In that case give your best estimate and say in the reason that the sequences are weakly informative.',
    '- Your scores are used only to rank antibodies against each other, so use the full range from 0 to 100 and do not give the same score to everything.',
    '- Give a reason in one short sentence that points to a feature of the sequences.',
    '- Report your answer by calling the report_risks tool.',
]
SYSTEM_PROMPT = '\n'.join(lines)

_one_assay = {
    'type': 'object',
    'properties': {
        'risk_score': {'type': 'integer', 'minimum': 0, 'maximum': 100},
        'reason': {'type': 'string'},
    },
    'required': ['risk_score', 'reason'],
}
REPORT_RISKS_TOOL = {
    'toolSpec': {
        'name': 'report_risks',
        'description': 'Report a 0-100 risk score and a short reason for each of the ten assays.',
        'inputSchema': {'json': {
            'type': 'object',
            'properties': {key: _one_assay for key in ASSAYS},
            'required': list(ASSAYS),
        }},
    }
}


def build_request(model_id: str, vh: str, vl: str) -> dict:
    return {
        'modelId': model_id,
        'system': [{'text': SYSTEM_PROMPT}],
        'messages': [{'role': 'user', 'content': [{'text': f'VH: {vh}\nVL: {vl}'}]}],
        'toolConfig': {'tools': [REPORT_RISKS_TOOL], 'toolChoice': {'tool': {'name': 'report_risks'}}},
        'inferenceConfig': {'maxTokens': 1500, 'temperature': 0.0},
    }


def read_scores(reply: dict) -> dict[str, int] | None:
    """{assay: score} from a reply, or None if any assay is missing or not an integer from 0 to 100."""
    calls = [b['toolUse'] for b in reply['output']['message']['content'] if 'toolUse' in b]
    answer = calls[0]['input'] if calls else {}
    result = {}
    for key in ASSAYS:
        item = answer.get(key)
        score = item.get('risk_score') if isinstance(item, dict) else None
        if isinstance(score, bool) or not isinstance(score, int) or not 0 <= score <= 100:
            return None
        result[key] = score
    return result


def run(inputs: pd.DataFrame, raw_dir: Path, client, model_id: str, redo: bool = False, log: Log = quiet) -> dict:
    """Ask Claude about each antibody that has no saved reply. Each valid reply is saved as soon as it arrives."""
    raw_dir = Path(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    todo = [r for r in inputs.itertuples() if redo or not (raw_dir / f'{r.antibody_id}.json').exists()]
    sent, invalid = 0, []
    for n, r in enumerate(todo, start=1):
        response = call(client, build_request(model_id, r.vh_protein_sequence, r.vl_protein_sequence))
        if read_scores(response) is None:
            invalid.append(r.antibody_id)
            continue
        save_reply(raw_dir / f'{r.antibody_id}.json', response)
        sent += 1
        if n % 10 == 0:
            log(f'  {n}/{len(todo)} antibodies')
    return {'sent': sent, 'invalid': invalid}


def scores(inputs: pd.DataFrame, raw_dir: Path) -> pd.DataFrame:
    """A 0-100 score for every antibody and assay, read from the saved replies."""
    rows, missing = {}, []
    for antibody_id in inputs['antibody_id']:
        path = Path(raw_dir) / f'{antibody_id}.json'
        parsed = read_scores(read_reply(path)) if path.exists() else None
        if parsed is None:
            missing.append(antibody_id)
        else:
            rows[antibody_id] = parsed
    if missing:
        raise ValueError(
            f'{len(missing)} of {len(inputs)} antibodies have no valid reply in {raw_dir} '
            f'(for example {missing[:3]}); run with --run-claude to ask Claude'
        )
    table = pd.DataFrame.from_dict(rows, orient='index')[list(ASSAYS)]
    table.index.name = 'antibody_id'
    return table
