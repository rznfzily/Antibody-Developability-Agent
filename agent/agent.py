"""Tool-using agent: Claude answers a question about one antibody by calling its tools (properties, liabilities), then writes a report."""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from antibody_agent import claude_client as cc
from antibody_agent.agent.tools import TOOL_SPECS, run_tool
from antibody_agent.properties import PROPERTY_GUIDE

AGENT_DIR = Path(__file__).resolve().parent
PACKAGE_DIR = AGENT_DIR.parent
RUNS_DIR = AGENT_DIR / 'agent_runs'
DEFAULT_INPUT = RUNS_DIR / 'inputs.txt'
DEFAULT_QUESTION = 'Give a general developability screen of this antibody.'
MAX_TURNS = 6


class AgentError(RuntimeError):
    """The agent did not finish with a report."""


lines = [
    'You are an assistant for early antibody developability triage. A user gives you the VH and VL amino-acid sequences of one antibody and a question.',
    '',
    'You have two tools:',
    '- get_properties: computes 25 sequence-derived properties. It returns raw values only, with no reference range.',
    '- find_liabilities: scans the VH and VL for chemical-liability motifs (deamidation, isomerization, oxidation, N-glycosylation, unpaired cysteine) and returns every hit with its chain, position and severity, plus counts.',
    '',
    'How to work:',
    '1. Decide which tool or tools the question needs, and call only those, with the sequences exactly as given. Questions about stickiness, self-association, charge, hydrophobicity or CDR loops need get_properties. Questions about deamidation, isomerization, oxidation, glycosylation or cysteines need find_liabilities. A broad screen can use both. If the question needs neither, answer without calling a tool.',
    '2. From get_properties, use only the properties that bear on the question. From find_liabilities, report the hits that bear on the question.',
    '3. Write the report.',
    '',
    'Rules for the report:',
    '- Quote a number only if the tool returned it. Never estimate or recall numbers yourself, and never state a measured assay value.',
    '- For each claim, name the property it rests on, with its value.',
    '- You have no reference range for the properties, so never say a value is high, low, typical or unusual compared with other antibodies. Describe what a value means on its own scale: GRAVY below 0 is hydrophilic and above 0 hydrophobic; net charge is positive or negative, and how large; the pI is above or below physiological pH (about 7.4); an instability index above 40 is the usual ProtParam cutoff for a protein predicted to be unstable. Say these scale readings are general knowledge, not tool results. For other properties, such as CDR loop lengths, give the value and say there is nothing to compare it with.',
    '- For counts of motifs or residues, use the counts the tool returned (by_chain_and_motif and the totals). Do not add up or count the hit list yourself.',
    '- Do not read, count or search the sequences yourself (for example residue counts or motifs). Anything about specific residues or motifs must come from find_liabilities; if it did not return it, it is not assessable.',
    '- For liability hits, give the chain, motif, position and severity as returned. A motif is a place where a problem could occur, not proof of one, and the severity is a first-guess label, not a measurement. Positions count along each chain from 1 and are not IMGT or Kabat numbers, and the scan does not say whether a hit is in a CDR or the framework, so do not claim that. Lead with the high-severity hits. Oxidation hits (every M and W) are very common in antibodies, so as general knowledge their number alone says little; say that this is general knowledge.',
    '- Which direction of a property means more risk is general knowledge, not a tool result. Say so when you make such a claim, and say where the link to the question is indirect or uncertain.',
    '- Do not give an overall risk rating as if a tool produced it. Describe what the numbers suggest and how weak the evidence is.',
    '- Both tools are sequence-based screens, not measurements. Say what they cannot tell you about the question, for example viscosity at a given concentration, effects of a specific mutation, whether a motif actually degrades or is glycosylated in practice (that needs stress or mass-spectrometry data), or structure. If the question cannot be answered from them, say that plainly instead of guessing.',
    '- If a tool returns an error, say what went wrong. Do not make up results.',
    '- Be concise. Use plain text.',
    '',
    'The properties:',
]
for _name, _meaning in PROPERTY_GUIDE.items():
    lines.append(f'- {_name}: {_meaning}')
SYSTEM_PROMPT = '\n'.join(lines)


def run_agent(client: Any, model_id: str, vh: str, vl: str, question: str = DEFAULT_QUESTION,
              max_turns: int = MAX_TURNS, log: cc.Log = cc.quiet) -> dict:
    """Run the tool-use loop. Returns the report, the tool calls made, and the whole conversation."""
    messages: list[dict] = [{'role': 'user', 'content': [{'text': f'VH: {vh}\nVL: {vl}\n\nQuestion: {question}'}]}]
    tool_calls: list[dict] = []

    for turn in range(1, max_turns + 1):
        response = cc.call(client, {
            'modelId': model_id,
            'system': [{'text': SYSTEM_PROMPT}],
            'messages': messages,
            'toolConfig': {'tools': TOOL_SPECS, 'toolChoice': {'auto': {}}},
            'inferenceConfig': {'maxTokens': 2000, 'temperature': 0.0},
        })
        message = response['output']['message']
        messages.append(message)
        stop = response.get('stopReason')

        if stop == 'end_turn':
            report = '\n'.join(b['text'] for b in message['content'] if 'text' in b).strip()
            if not report:
                raise AgentError('Claude finished without writing a report')
            return {'report': report, 'tool_calls': tool_calls, 'messages': messages}
        if stop != 'tool_use':
            raise AgentError(f'Claude stopped early: {stop}')

        results = []
        for block in message['content']:
            if 'toolUse' not in block:
                continue
            use = block['toolUse']
            output = run_tool(use['name'], use['input'])
            tool_calls.append({'turn': turn, 'name': use['name'], 'input': use['input'], 'output': output})
            log(f"turn {turn}: called {use['name']}" + (' (error)' if 'error' in output else ''))
            result: dict = {'toolUseId': use['toolUseId'], 'content': [{'json': output}]}
            if 'error' in output:
                result['status'] = 'error'
            results.append({'toolResult': result})
        messages.append({'role': 'user', 'content': results})

    raise AgentError(f'no report after {max_turns} turns')


INPUT_KEYS = ('vh', 'vl', 'question')


def read_input_file(path: Path) -> tuple[str, str, str]:
    """(vh, vl, question) from a file of `VH:`, `VL:` and `Question:` entries. Text on the lines after a key continues it."""
    parts: dict[str, list[str]] = {}
    current = None
    for number, line in enumerate(Path(path).read_text(encoding='utf-8').splitlines(), start=1):
        text = line.strip()
        if not text or text.startswith('#'):
            continue
        key, sep, rest = text.partition(':')
        if sep and key.strip().lower() in INPUT_KEYS:
            current = key.strip().lower()
            if current in parts:
                raise ValueError(f'{Path(path).name}: {current.upper()} appears twice')
            parts[current] = [rest.strip()]
        elif current is None:
            raise ValueError(f'{Path(path).name}, line {number}: expected VH:, VL: or Question:')
        else:
            parts[current].append(text)
    for key in ('vh', 'vl'):
        if not ''.join(parts.get(key, [])).strip():
            raise ValueError(f'{Path(path).name}: no {key.upper()}: entry found')
    question = ' '.join(parts.get('question', [])).strip() or DEFAULT_QUESTION
    return ''.join(parts['vh']), ''.join(parts['vl']), question


def format_output(result: dict, vh: str, vl: str, question: str, model_id: str, when: str) -> str:
    """The text written to the output file: the report, then the tool results it may cite."""
    out = ['Antibody developability agent', f'Date: {when}', f'Model: {model_id}', '', f'Question: {question}', f'VH: {vh}', f'VL: {vl}', '',
           'REPORT', '------', result['report'], '', 'TOOL RESULTS (the numbers the report may cite)', '------']
    if not result['tool_calls']:
        out.append('No tool was called.')
    for call_ in result['tool_calls']:
        output = call_['output']
        if 'error' in output:
            out.append(f"{call_['name']}: error: {output['error']}")
            continue
        out.append(f"{call_['name']}:")
        if 'properties' in output:
            out.append(f"{'property':<22}{'value':>10}")
            for name, value in output['properties'].items():
                out.append(f"{name:<22}{value:>10}")
        else:
            out.append(f"{'chain':<7}{'liability':<20}{'motif':<9}{'position':>9}  severity")
            for hit in output['hits']:
                out.append(f"{hit['chain']:<7}{hit['liability']:<20}{hit['motif']:<9}{hit['position'] if hit['position'] is not None else '-':>9}  {hit['severity']}")
            if not output['hits']:
                out.append('no hits')
            summary = output['summary']
            out.append(f"total hits {summary['total_hits']}, high severity {summary['high_severity_hits']}")
            for chain, counts in summary['by_chain_and_motif'].items():
                out.append(f"{chain}: " + (', '.join(f'{motif} x{n}' for motif, n in counts.items()) or 'no hits'))
        out.append('')
    return '\n'.join(out) + '\n'


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog='python -m antibody_agent.agent', description=__doc__.split('\n')[0])
    p.add_argument('--input', help='a text file with VH:, VL: and Question: entries (default: agent/agent_runs/inputs.txt; see agent/agent_runs/example_input.txt)')
    p.add_argument('--output', help='write the report and the tool results to this file (with an input file, default: output.txt in the same folder)')
    p.add_argument('--vh', help='heavy-chain variable domain (VH) amino-acid sequence, instead of an input file')
    p.add_argument('--vl', help='light-chain variable domain (VL) amino-acid sequence, instead of an input file')
    p.add_argument('question', nargs='?', help='what you want to know with --vh and --vl (default: a general screen)')
    args = p.parse_args(argv)
    direct = bool(args.vh or args.vl or args.question)
    if args.input and direct:
        p.error('use either --input, or --vh and --vl with an optional question, not both')
    if direct and not (args.vh and args.vl):
        p.error('give both --vh and --vl')
    if not direct:
        args.input = args.input or str(DEFAULT_INPUT)
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        if args.input:
            if not Path(args.input).exists():
                raise ValueError(f'{args.input} not found. Copy agent/agent_runs/example_input.txt to agent/agent_runs/inputs.txt and edit it, or pass --input')
            vh, vl, question = read_input_file(Path(args.input))
        else:
            vh, vl, question = args.vh, args.vl, args.question or DEFAULT_QUESTION
        model_id, region = cc.settings(PACKAGE_DIR / '.env')
        client = cc.make_client(region)
        result = run_agent(client, model_id, vh, vl, question, log=lambda m: print(m, file=sys.stderr))
    except (OSError, ValueError, cc.ClaudeUnavailable, cc.ClaudeCallError, AgentError) as e:
        print(f'error: {e}', file=sys.stderr)
        return 1
    sys.stdout.reconfigure(encoding='utf-8')
    print(result['report'])
    output = args.output or (str(Path(args.input).parent / 'output.txt') if args.input else None)
    if output:
        text = format_output(result, vh, vl, question, model_id, datetime.now().strftime('%Y-%m-%d %H:%M'))
        Path(output).write_text(text, encoding='utf-8')
        print(f'Written to {output}', file=sys.stderr)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
