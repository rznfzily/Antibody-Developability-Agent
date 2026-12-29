"""Risky / not-risky labels from the measured assays and the frozen cutoffs."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd


def load_cutoffs(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding='utf-8'))


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verify_outputs_checksum(outputs_path: Path, config: dict) -> None:
    """Raise if outputs.csv is not the file the cutoffs were made from (line endings are ignored)."""
    data = Path(outputs_path).read_bytes()
    lf = data.replace(b'\r\n', b'\n')
    accepted = {_sha256(data), _sha256(lf), _sha256(lf.replace(b'\n', b'\r\n'))}
    if config['source_sha256'] not in accepted:
        raise ValueError(
            f"{Path(outputs_path).name} does not match the file the label cutoffs were made from "
            f"(expected sha256 {config['source_sha256']})"
        )


def build_labels(outputs: pd.DataFrame, config: dict) -> pd.DataFrame:
    """One 0/1/NaN column per assay, named `<assay>_risky`; NaN means the antibody was not measured."""
    values = outputs.set_index('antibody_id')
    if not values.index.is_unique:
        raise ValueError('antibody_id must be unique in outputs')
    missing = [k for k in config['assays'] if k not in values.columns]
    if missing:
        raise ValueError(f'assay columns not found in outputs: {missing}')

    labels = pd.DataFrame(index=values.index)
    for key, assay in config['assays'].items():
        v = values[key]
        beyond = v >= assay['cutoff'] if assay['risky_when'] == 'high' else v <= assay['cutoff']
        labels[f'{key}_risky'] = beyond.astype(float).where(v.notna())
    return labels


def load_labels(outputs_path: Path, config_path: Path) -> pd.DataFrame:
    config = load_cutoffs(config_path)
    verify_outputs_checksum(outputs_path, config)
    return build_labels(pd.read_csv(outputs_path), config)
