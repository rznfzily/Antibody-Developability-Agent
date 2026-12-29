"""Score a setup's 0-100 (or any) risk scores against the labels, and put setups side by side."""
from __future__ import annotations

import pandas as pd

RATES = ['precision', 'recall', 'specificity', 'accuracy']


def score_setup(scores: pd.DataFrame, labels: pd.DataFrame, fraction: float) -> pd.DataFrame:
    """Flag scores at or above the (1 - fraction) quantile of each assay, then count against the labels.

    Ties at the cut are all flagged, so the number flagged can exceed fraction. Only antibodies with a label count.
    """
    rows = []
    for key in scores.columns:
        s = scores[key]
        flagged = s >= s.quantile(1 - fraction)

        y_all = labels.loc[s.index, f'{key}_risky']
        keep = y_all.notna()
        y = y_all[keep].astype(int)
        f = flagged[keep]

        rows.append({
            'assay': key,
            'n_measured': len(y),
            'truly_risky': int((y == 1).sum()),
            'flagged': int(f.sum()),
            'caught': int((f & (y == 1)).sum()),
            'false_alarms': int((f & (y == 0)).sum()),
            'missed': int((~f & (y == 1)).sum()),
            'correct_passes': int((~f & (y == 0)).sum()),
        })
    counts = [c for c in rows[0] if c != 'assay']
    rows.append({'assay': f'ALL {len(scores.columns)} ASSAYS', **{c: sum(r[c] for r in rows) for c in counts}})

    table = pd.DataFrame(rows).set_index('assay')
    table['precision'] = table['caught'] / table['flagged']
    table['recall'] = table['caught'] / table['truly_risky']
    table['specificity'] = table['correct_passes'] / (table['correct_passes'] + table['false_alarms'])
    table['accuracy'] = (table['caught'] + table['correct_passes']) / table['n_measured']
    table[RATES] = table[RATES].round(3)
    return table


def build_comparison(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """One row per assay: truly risky count, then `caught/flagged (precision)` for each setup."""
    names = list(tables)
    first = tables[names[0]]
    for name in names[1:]:
        if not tables[name].index.equals(first.index):
            raise ValueError(f'{name} has different assay rows from {names[0]}')

    def cell(row: pd.Series) -> str:
        precision = 'n/a' if pd.isna(row['precision']) else f"{row['precision']:.2f}"
        return f"{int(row['caught'])}/{int(row['flagged'])} ({precision})"

    comparison = pd.DataFrame({name: tables[name].apply(cell, axis=1) for name in names})
    comparison.insert(0, 'truly_risky', first['truly_risky'].astype(int))
    return comparison
