"""One figure with a predicted-versus-actual matrix per setup, side by side."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.figure import Figure


def plot_confusion_matrices(tables: dict[str, pd.DataFrame], title: str, save_to: Path) -> None:
    """Each panel pools all assays (the last row of the table). Cell shading is the share of the row, so it is comparable across panels."""
    fig = Figure(figsize=(5.5 * len(tables), 5))
    axes = fig.subplots(1, len(tables), squeeze=False)
    for ax, (name, table) in zip(axes[0], tables.items()):
        r = table.iloc[-1]
        counts = np.array([[r['caught'], r['missed']], [r['false_alarms'], r['correct_passes']]]).astype(int)
        totals = counts.sum(axis=1, keepdims=True)
        share = np.divide(counts, totals, out=np.zeros(counts.shape), where=totals > 0)
        ax.imshow(share, cmap='Blues', vmin=0, vmax=1)
        for i in range(2):
            for j in range(2):
                ax.text(j, i, f'{counts[i, j]:,}\n({share[i, j]:.0%})', ha='center', va='center',
                        color='white' if share[i, j] > 0.5 else 'black', fontsize=12)
        ax.set_xticks([0, 1], ['Flagged', 'Not flagged'])
        ax.set_yticks([0, 1], ['Truly risky', 'Not risky'])
        ax.set_xlabel('Predicted')
        ax.set_ylabel('Actual')
        ax.tick_params(length=0)
        ax.set_title(f"{name}\nprecision {r['precision']:.2f}, recall {r['recall']:.2f}", fontsize=11)
    fig.suptitle(title, fontsize=13)
    fig.tight_layout()
    Path(save_to).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(save_to, dpi=150, bbox_inches='tight')
