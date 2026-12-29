"""Setup 1, tools only: each assay's score is one tool property, with its sign set so higher means riskier."""
from __future__ import annotations

import pandas as pd


def scores(props: pd.DataFrame, rules: dict) -> pd.DataFrame:
    """`rules` is the `assays` section of baseline_rules.json: {assay: {feature, risky_when, ...}}."""
    columns = {}
    for key, rule in rules.items():
        if rule.get('rule', 'x') is None or 'feature' not in rule:
            raise ValueError(f'{key} has no rule; every assay needs a feature and a direction')
        if rule['feature'] not in props.columns:
            raise ValueError(f"{key}: feature {rule['feature']} is not in the properties table")
        if rule['risky_when'] not in ('high', 'low'):
            raise ValueError(f"{key}: risky_when must be 'high' or 'low', got {rule['risky_when']!r}")
        columns[key] = props[rule['feature']] * (1 if rule['risky_when'] == 'high' else -1)
    return pd.DataFrame(columns)
