"""The two tools, shared by the agent and the MCP server: sequence properties and chemical-liability motifs."""
from __future__ import annotations

from typing import Any

from antibody_agent.agent import liabilities
from antibody_agent.properties import compute_properties

AMINO_ACIDS = set('ACDEFGHIKLMNPQRSTVWY')


class ToolError(ValueError):
    """The tool could not run on this input. The message is sent back to Claude."""


def clean_sequence(seq: Any, name: str) -> str:
    if not isinstance(seq, str):
        raise ToolError(f'{name} must be a string of amino-acid letters')
    cleaned = ''.join(seq.split()).upper()
    if not cleaned:
        raise ToolError(f'{name} is empty')
    bad = sorted(set(cleaned) - AMINO_ACIDS)
    if bad:
        raise ToolError(f'{name} has characters that are not standard amino acids: {"".join(bad)}')
    return cleaned


def get_properties(vh: str, vl: str) -> dict:
    """The 25 sequence-derived properties of one antibody (raw values, no reference range)."""
    vh, vl = clean_sequence(vh, 'vh'), clean_sequence(vl, 'vl')
    try:
        return {'properties': compute_properties(vh, vl)}
    except Exception as e:
        raise ToolError(f'could not number the sequences as an antibody VH and VL ({type(e).__name__}: {e})') from e


def find_liabilities(vh: str, vl: str) -> dict:
    """Chemical-liability motifs in the VH and VL sequences, with counts."""
    vh, vl = clean_sequence(vh, 'vh'), clean_sequence(vl, 'vl')
    hits = liabilities.find_liabilities(vh, vl)
    return {'hits': hits, 'summary': liabilities.summarise(hits)}


SEQUENCE_SCHEMA = {'json': {
    'type': 'object',
    'properties': {
        'vh': {'type': 'string', 'description': 'Heavy-chain variable domain (VH) amino-acid sequence'},
        'vl': {'type': 'string', 'description': 'Light-chain variable domain (VL) amino-acid sequence'},
    },
    'required': ['vh', 'vl'],
}}

PROPERTIES_SPEC = {'toolSpec': {
    'name': 'get_properties',
    'description': (
        'Compute 25 sequence-derived properties from the antibody VH and VL amino-acid sequences: isoelectric point, '
        'net charge, hydropathy and instability index for VH, VL and the two joined, the lengths of the six CDR loops, '
        'and charge and hydropathy of the CDRs joined. It returns the raw values only, with no reference range or '
        'comparison with other antibodies. Call it at most once per antibody.'),
    'inputSchema': SEQUENCE_SCHEMA,
}}

LIABILITIES_SPEC = {'toolSpec': {
    'name': 'find_liabilities',
    'description': (
        'Scan the VH and VL amino-acid sequences for chemical-liability motifs: deamidation (NG high, N followed by S, T '
        'or N medium), isomerization (DG high, D followed by S, T or D medium), oxidation (every M and W, medium), '
        'N-glycosylation (N, then any letter except P, then S or T; high) and an odd number of cysteines (unpaired '
        'cysteine; high). Returns every hit with its chain, motif, position (counted from 1 along that chain, not IMGT '
        'numbering) and severity, plus counts: in total, per liability and severity, and per chain and motif (for example '
        'how many W in the VH). Severity is a first-guess label from the motif, not a '
        'measurement. It does not say whether a hit is in a CDR or the framework. Call it at most once per antibody.'),
    'inputSchema': SEQUENCE_SCHEMA,
}}

TOOLS = {'get_properties': get_properties, 'find_liabilities': find_liabilities}
TOOL_SPECS = [PROPERTIES_SPEC, LIABILITIES_SPEC]


def run_tool(name: str, arguments: Any) -> dict:
    """Run a tool for Claude. Problems come back as {'error': ...} so Claude can read them and carry on."""
    tool = TOOLS.get(name)
    if tool is None:
        return {'error': f'unknown tool {name!r}'}
    if not isinstance(arguments, dict) or set(arguments) != {'vh', 'vl'}:
        return {'error': 'bad arguments: expected exactly vh and vl'}
    try:
        return tool(**arguments)
    except ToolError as e:
        return {'error': str(e)}
