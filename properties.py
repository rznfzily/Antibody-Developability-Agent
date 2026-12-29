"""Sequence properties computed from VH and VL: the 25 numbers the tools-only setup and Claude use."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
from Bio.SeqUtils.ProtParam import ProteinAnalysis

CHAINS = {'vh': 'the VH chain', 'vl': 'the VL chain', 'fv': 'the VH and VL joined'}
BASE = {
    'pi': 'isoelectric point',
    'charge_ph7_4': 'net charge at pH 7.4',
    'charge_ph6_0': 'net charge at pH 6.0',
    'gravy': 'mean hydropathy (higher means more hydrophobic)',
    'instability_index': 'instability index (higher means a less stable protein)',
}
PROPERTY_GUIDE = {f'{c}_{k}': f'{v} of {CHAINS[c]}' for c in CHAINS for k, v in BASE.items()}
for _label, _chain in (('h', 'heavy'), ('l', 'light')):
    for _i in (1, 2, 3):
        PROPERTY_GUIDE[f'{_label}_cdr{_i}_len'] = f'length of the {_chain}-chain CDR{_i} loop'
PROPERTY_GUIDE.update({
    'cdr_total_len': 'total length of the six CDR loops',
    'cdr_gravy': 'mean hydropathy of the six CDR loops joined (higher means more hydrophobic)',
    'cdr_charge_ph7_4': 'net charge of the six CDR loops joined, at pH 7.4',
    'cdr_charge_ph6_0': 'net charge of the six CDR loops joined, at pH 6.0',
})


def sequence_properties(seq: str) -> dict[str, float]:
    p = ProteinAnalysis(seq)
    return {
        'pi': round(p.isoelectric_point(), 2),
        'charge_ph7_4': round(p.charge_at_pH(7.4), 2),
        'charge_ph6_0': round(p.charge_at_pH(6.0), 2),
        'gravy': round(p.gravy(), 3),
        'instability_index': round(p.instability_index(), 2),
    }


def properties_from_chains(vh: str, vl: str, vh_chain: Any, vl_chain: Any) -> dict[str, float]:
    if vh_chain.chain_type != 'H':
        raise ValueError(f'VH was numbered as chain type {vh_chain.chain_type}, expected H')
    if vl_chain.chain_type not in ('K', 'L'):
        raise ValueError(f'VL was numbered as chain type {vl_chain.chain_type}, expected K or L')

    out: dict[str, float] = {}
    for name, seq in (('vh', vh), ('vl', vl), ('fv', vh + vl)):
        out.update({f'{name}_{k}': v for k, v in sequence_properties(seq).items()})

    cdrs = ''
    for label, chain in (('h', vh_chain), ('l', vl_chain)):
        for i, cdr in enumerate((chain.cdr1_seq, chain.cdr2_seq, chain.cdr3_seq), start=1):
            out[f'{label}_cdr{i}_len'] = len(cdr)
            cdrs += cdr

    cdr_props = sequence_properties(cdrs)
    out['cdr_total_len'] = len(cdrs)
    out['cdr_gravy'] = cdr_props['gravy']
    out['cdr_charge_ph7_4'] = cdr_props['charge_ph7_4']
    out['cdr_charge_ph6_0'] = cdr_props['charge_ph6_0']
    return out


def compute_properties(vh: str, vl: str) -> dict[str, float]:
    from abnumber import Chain

    vh_chain = Chain(vh, scheme='imgt', use_anarcii=True)
    vl_chain = Chain(vl, scheme='imgt', use_anarcii=True)
    return properties_from_chains(vh, vl, vh_chain, vl_chain)


def compute_all_properties(inputs: pd.DataFrame) -> pd.DataFrame:
    """Properties for every antibody, numbering all chains in one batch (much faster than one at a time)."""
    from abnumber import Chain

    seqs: dict[str, str] = {}
    for r in inputs.itertuples():
        seqs[f'{r.antibody_id}|VH'] = r.vh_protein_sequence
        seqs[f'{r.antibody_id}|VL'] = r.vl_protein_sequence
    chains, failed = Chain.batch(seqs, scheme='imgt', use_anarcii=True)
    if failed:
        raise ValueError(f'{len(failed)} chains could not be numbered, for example {list(failed)[:5]}')

    rows = []
    for r in inputs.itertuples():
        vh_key, vl_key = f'{r.antibody_id}|VH', f'{r.antibody_id}|VL'
        row = {'antibody_id': r.antibody_id}
        row.update(properties_from_chains(seqs[vh_key], seqs[vl_key], chains[vh_key], chains[vl_key]))
        rows.append(row)
    return pd.DataFrame(rows).set_index('antibody_id')


def load_or_compute_properties(inputs: pd.DataFrame, cache_path: Path, recompute: bool = False) -> pd.DataFrame:
    """Read the saved properties if they match inputs; otherwise compute them and save."""
    cache_path = Path(cache_path)
    if cache_path.exists() and not recompute:
        cached = pd.read_csv(cache_path).set_index('antibody_id')
        if cached.index.tolist() == inputs['antibody_id'].tolist():
            return cached
    props = compute_all_properties(inputs)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    props.reset_index().to_csv(cache_path, index=False)
    return props
