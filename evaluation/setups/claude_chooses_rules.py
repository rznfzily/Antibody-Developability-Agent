"""Setup 3, Claude chooses the rules: Claude picks properties and directions once per assay, code scores every antibody."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from antibody_agent.evaluation.assays import ASSAYS
from antibody_agent.claude_client import Log, call, quiet, read_reply, save_reply
from antibody_agent.properties import PROPERTY_GUIDE

PROPERTY_NAMES = list(PROPERTY_GUIDE)

lines = [
    'You are an expert in therapeutic antibody developability.',
    '',
    'You are given one lab assay at a time. Decide which sequence-derived properties best indicate that an antibody will do badly on that assay, and in which direction.',
    '',
    'Choose 1 to 3 properties from the list below. For each one, say whether a high value or a low value means higher risk.',
    '',
    'Rules:',
    '- You see no antibody sequences, no property values and no measurements. Decide from what you know about what the assay measures and what each property describes.',
    '- Each antibody will be scored later by turning every chosen property into a percentile among 246 antibodies (flipped if low is risky) and averaging them with equal weights. Choose only properties you believe carry real signal; one property is fine.',
    '- Give a reason in one or two sentences that links the assay to the properties you chose.',
    '- Report your answer by calling the choose_rule tool.',
    '',
    'The properties:',
]
for _name, _meaning in PROPERTY_GUIDE.items():
    lines.append(f'- {_name}: {_meaning}')
SYSTEM_PROMPT = '\n'.join(lines)

CHOOSE_RULE_TOOL = {
    'toolSpec': {
        'name': 'choose_rule',
        'description': 'Choose 1 to 3 properties for this assay, with the direction in which each one means higher risk, and a short reason.',
        'inputSchema': {'json': {
            'type': 'object',
            'properties': {
                'properties': {
                    'type': 'array', 'minItems': 1, 'maxItems': 3,
                    'items': {
                        'type': 'object',
                        'properties': {
                            'property': {'type': 'string', 'enum': PROPERTY_NAMES},
                            'risky_when': {'type': 'string', 'enum': ['high', 'low']},
                        },
                        'required': ['property', 'risky_when'],
                    },
                },
                'reason': {'type': 'string'},
            },
            'required': ['properties', 'reason'],
        }},
    }
}


def build_request(model_id: str, assay_key: str) -> dict:
    name, meaning = ASSAYS[assay_key]
    return {
        'modelId': model_id,
        'system': [{'text': SYSTEM_PROMPT}],
        'messages': [{'role': 'user', 'content': [{'text': f'Assay: {assay_key}\n{name}. {meaning}'}]}],
        'toolConfig': {'tools': [CHOOSE_RULE_TOOL], 'toolChoice': {'tool': {'name': 'choose_rule'}}},
        'inferenceConfig': {'maxTokens': 1000, 'temperature': 0.0},
    }


def read_choice(reply: dict) -> tuple[list[tuple[str, str]], str] | None:
    """([(property, risky_when), ...], reason) from a reply, or None if it is not valid."""
    calls = [b['toolUse'] for b in reply['output']['message']['content'] if 'toolUse' in b]
    answer = calls[0]['input'] if calls else {}
    items = answer.get('properties')
    if not isinstance(items, list) or not 1 <= len(items) <= 3:
        return None
    chosen = []
    for item in items:
        if not isinstance(item, dict) or item.get('property') not in PROPERTY_GUIDE or item.get('risky_when') not in ('high', 'low'):
            return None
        chosen.append((item['property'], item['risky_when']))
    if len({p for p, _ in chosen}) != len(chosen):
        return None
    return chosen, str(answer.get('reason', ''))


def run(assays: list[str], raw_dir: Path, client, model_id: str, redo: bool = False, log: Log = quiet) -> dict:
    """Ask Claude about each assay that has no saved reply. Each valid reply is saved as soon as it arrives."""
    raw_dir = Path(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    sent, invalid = 0, []
    for key in assays:
        path = raw_dir / f'{key}.json'
        if path.exists() and not redo:
            continue
        response = call(client, build_request(model_id, key))
        if read_choice(response) is None:
            invalid.append(key)
            continue
        save_reply(path, response)
        sent += 1
        log(f'  {key}: saved')
    return {'sent': sent, 'invalid': invalid}


def choices(raw_dir: Path, assays: list[str]) -> dict[str, tuple[list[tuple[str, str]], str]]:
    result, missing = {}, []
    for key in assays:
        path = Path(raw_dir) / f'{key}.json'
        parsed = read_choice(read_reply(path)) if path.exists() else None
        if parsed is None:
            missing.append(key)
        else:
            result[key] = parsed
    if missing:
        raise ValueError(f'no valid reply for {missing} in {raw_dir}; run with --run-claude to ask Claude')
    return result


def percentile(ref_values: np.ndarray, values: np.ndarray) -> np.ndarray:
    """Share of reference values below each value, plus half the share equal to it, times 100."""
    ref = np.sort(ref_values)
    left = np.searchsorted(ref, values, side='left')
    right = np.searchsorted(ref, values, side='right')
    return (left + right) / 2 / len(ref) * 100


def rule_scores(reference: pd.DataFrame, chosen: list[tuple[str, str]]) -> np.ndarray:
    parts = []
    for name, risky_when in chosen:
        pct = percentile(reference[name].to_numpy(), reference[name].to_numpy())
        parts.append(pct if risky_when == 'high' else 100 - pct)
    return np.mean(parts, axis=0)


def scores(reference: pd.DataFrame, raw_dir: Path, assays: list[str] | None = None) -> pd.DataFrame:
    """A 0-100 score for every antibody in `reference` and each assay. The percentile reference is `reference` itself."""
    if set(PROPERTY_GUIDE) != set(reference.columns):
        raise ValueError('the properties table does not have the 25 properties Claude was told about')
    assays = list(ASSAYS) if assays is None else assays
    chosen = choices(raw_dir, assays)
    table = pd.DataFrame({key: rule_scores(reference, chosen[key][0]) for key in assays}, index=reference.index)
    table.index.name = 'antibody_id'
    return table
