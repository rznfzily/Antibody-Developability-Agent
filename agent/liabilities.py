"""Chemical-liability scan of VH and VL: sequence motifs where an antibody can degrade or change.

A motif is a place where a problem could occur, not proof of one. The severity labels are first guesses, not measurements.
"""
from __future__ import annotations

import re

LIABILITY_NAMES = ['deamidation', 'isomerization', 'oxidation', 'n_glycosylation', 'unpaired_cysteine']

# (liability, regex pattern, severity). [STN] means any one of S, T or N; [^P] means any letter except P.
LIABILITY_PATTERNS = [
    ('deamidation', 'NG', 'high'),
    ('deamidation', 'N[STN]', 'medium'),
    ('isomerization', 'DG', 'high'),
    ('isomerization', 'D[STD]', 'medium'),
    ('oxidation', 'M', 'medium'),
    ('oxidation', 'W', 'medium'),
    ('n_glycosylation', 'N[^P][ST]', 'high'),
]


def check_unpaired_cysteine(sequence: str) -> list[dict]:
    """One hit with no position if the cysteine count is odd; an odd count cannot say which one is unpaired."""
    n_cys = sequence.count('C')
    if n_cys % 2 == 0:
        return []
    return [{'liability': 'unpaired_cysteine', 'motif': f'{n_cys} Cys', 'position': None, 'severity': 'high'}]


def find_motifs(sequence: str, liability: str, pattern: str, severity: str) -> list[dict]:
    """One hit for every place the pattern appears, overlapping matches included. Positions count from 1."""
    hits = []
    # The lookahead (?=...) lets overlapping matches, such as NN and NG in NNG, all be found.
    for match in re.finditer(f'(?=({pattern}))', sequence):
        hits.append({'liability': liability, 'motif': match.group(1), 'position': match.start() + 1, 'severity': severity})
    return hits


def find_liabilities(vh: str, vl: str) -> list[dict]:
    """Every hit in both chains, labelled with its chain and sorted by chain, then position."""
    hits = []
    for chain, seq in (('VH', vh), ('VL', vl)):
        found = check_unpaired_cysteine(seq)
        for liability, pattern, severity in LIABILITY_PATTERNS:
            found += find_motifs(seq, liability, pattern, severity)
        for hit in found:
            hit['chain'] = chain
        hits += found
    return sorted(hits, key=lambda h: (h['chain'], h['position'] or 0))


def summarise(hits: list[dict]) -> dict:
    """Counts of hits: in total, high severity, per liability and severity (every liability is listed, even with zero),
    and per chain and motif (for example how many W in the VH), most frequent first."""
    by_liability = {name: {'high': 0, 'medium': 0} for name in LIABILITY_NAMES}
    by_chain_and_motif: dict[str, dict[str, int]] = {'VH': {}, 'VL': {}}
    for hit in hits:
        by_liability[hit['liability']][hit['severity']] += 1
        counts = by_chain_and_motif[hit['chain']]
        counts[hit['motif']] = counts.get(hit['motif'], 0) + 1
    for chain, counts in by_chain_and_motif.items():
        by_chain_and_motif[chain] = dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))
    return {
        'total_hits': len(hits),
        'high_severity_hits': sum(1 for h in hits if h['severity'] == 'high'),
        'by_liability': by_liability,
        'by_chain_and_motif': by_chain_and_motif,
    }
