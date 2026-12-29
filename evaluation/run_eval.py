"""Run the eval: tools only, Claude without tools, Claude chooses the rules.

By default the saved reference replies are replayed and no AWS access is needed. With --run-claude, Claude is asked again.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from antibody_agent import claude_client as cc
from antibody_agent.evaluation.assays import ASSAYS
from antibody_agent.evaluation.labels import load_cutoffs, load_labels
from antibody_agent.evaluation.plots import plot_confusion_matrices
from antibody_agent.properties import load_or_compute_properties
from antibody_agent.evaluation.scoring import build_comparison, score_setup
from antibody_agent.evaluation.setups import claude_chooses_rules, claude_no_tools, tools_only

SETUPS = {
    'tools_only': 'Tools only',
    'claude_no_tools': 'Claude, no tools',
    'claude_chooses_rules': 'Claude chooses rules',
}
CLAUDE_SETUPS = ['claude_no_tools', 'claude_chooses_rules']


EVAL_DIR = Path(__file__).resolve().parent
PACKAGE_DIR = EVAL_DIR.parent


def find_root(arg: str | None) -> Path:
    return Path(arg).resolve() if arg else EVAL_DIR


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog='python -m antibody_agent.evaluation', description=__doc__.split('\n')[0])
    p.add_argument('--setup', choices=[*SETUPS, 'all'], default='all', help='which setup to run (default: all)')
    p.add_argument('--run-claude', action='store_true', help='ask Claude through Bedrock instead of replaying the reference replies')
    p.add_argument('--redo', action='store_true', help='with --run-claude: ask again even where a reply is already saved')
    p.add_argument('--limit', type=int, help='use only the first N antibodies (results go to results/limited_N/)')
    p.add_argument('--yes', action='store_true', help='with --run-claude: do not ask for confirmation')
    p.add_argument('--recompute-properties', action='store_true', help='rebuild tool_properties.csv even if it exists')
    p.add_argument('--root', help='folder holding config/, data/ and reference_run/ (default: the evaluation folder)')
    return p.parse_args(argv)


def reply_dir(root: Path, setup: str, run_model: str | None) -> Path:
    if run_model:
        return cc.raw_dir_for(root / 'results' / 'claude_runs' / setup, run_model)
    try:
        return cc.find_raw_dir(root / 'reference_run' / setup)
    except FileNotFoundError as e:
        raise FileNotFoundError(f'{e}. Run with --run-claude to create the replies.') from e


def pending(setup: str, inputs: pd.DataFrame, raw_dir: Path, redo: bool) -> int:
    if setup == 'claude_no_tools':
        keys = inputs['antibody_id'].tolist()
    else:
        keys = list(ASSAYS)
    return len(keys) if redo else sum(not (raw_dir / f'{k}.json').exists() for k in keys)


def confirm(n_calls: int, model_id: str, region: str) -> None:
    if not sys.stdin.isatty():
        raise ValueError('not an interactive terminal: add --yes to confirm the Bedrock calls')
    answer = input(f'This will make {n_calls} Bedrock calls with {model_id} in {region}. Continue? [y/N] ')
    if answer.strip().lower() not in ('y', 'yes'):
        raise ValueError('cancelled, no calls were made')


def run_claude_setups(chosen, inputs, dirs, client, model_id, region, args) -> None:
    plan = {s: pending(s, inputs, dirs[s], args.redo) for s in chosen}
    total = sum(plan.values())
    if total and not args.yes:
        confirm(total, model_id, region)
    for setup in chosen:
        if not plan[setup]:
            print(f'{SETUPS[setup]}: all replies already saved')
            continue
        print(f'{SETUPS[setup]}: asking Claude {plan[setup]} time(s)')
        if setup == 'claude_no_tools':
            result = claude_no_tools.run(inputs, dirs[setup], client, model_id, redo=args.redo, log=print)
        else:
            result = claude_chooses_rules.run(list(ASSAYS), dirs[setup], client, model_id, redo=args.redo, log=print)
        if result['invalid']:
            raise ValueError(f"{SETUPS[setup]}: {len(result['invalid'])} replies were incomplete and not saved "
                             f"({result['invalid'][:5]}); run the same command again to retry them")


def summarise(mode: str, model_lines: list[str], tables: dict[str, pd.DataFrame], fraction: float, out_dir: Path) -> None:
    first = next(iter(tables.values())).iloc[-1]
    print('\nAntibody developability eval')
    print(f'Mode:            {mode}')
    for line in model_lines:
        print(f'Claude replies:  {line}')
    print(f"Labels:          {int(first['truly_risky']):,} truly risky of {int(first['n_measured']):,} antibody-assay measurements (outputs.csv checksum OK)\n")
    print(f"{'Setup':<24}{'Flagged':>9}{'Caught':>8}{'Precision':>11}{'Recall':>8}")
    for name, table in tables.items():
        r = table.iloc[-1]
        print(f"{name:<24}{int(r['flagged']):>9,}{int(r['caught']):>8,}{r['precision']:>11.2f}{r['recall']:>8.2f}")
    target = fraction * first['n_measured']
    for name, table in tables.items():
        flagged = int(table.iloc[-1]['flagged'])
        if flagged > 1.5 * target:
            print(f'Note: {name} flagged {flagged:,} of {int(first["n_measured"]):,} (target about {fraction:.0%}) because its scores tie at the cut; '
                  'compare precision, not caught or recall.')
    print(f'Written to {out_dir}')


def run(args: argparse.Namespace) -> int:
    root = find_root(args.root)
    chosen = list(SETUPS) if args.setup == 'all' else [args.setup]
    claude_chosen = [s for s in chosen if s in CLAUDE_SETUPS]

    config = load_cutoffs(root / 'config' / 'label_cutoffs.json')
    if list(config['assays']) != list(ASSAYS):
        raise ValueError('the assays in label_cutoffs.json do not match the assays Claude is told about')
    labels = load_labels(root / 'data' / 'processed' / 'outputs.csv', root / 'config' / 'label_cutoffs.json')
    fraction = config['worst_fraction']

    inputs_all = pd.read_csv(root / 'data' / 'processed' / 'inputs.csv')
    inputs = inputs_all.head(args.limit) if args.limit else inputs_all
    out_dir = root / 'results' / (f'limited_{args.limit}' if args.limit else '')

    client = model_id = region = None
    if args.run_claude and claude_chosen:
        model_id, region = cc.settings(root / '.env' if (root / '.env').exists() else PACKAGE_DIR / '.env')
        client = cc.make_client(region)
    dirs = {s: reply_dir(root, s, model_id) for s in claude_chosen}
    if client is not None:
        run_claude_setups(claude_chosen, inputs, dirs, client, model_id, region, args)

    props = None
    if any(s != 'claude_no_tools' for s in chosen):
        cache = root / 'data' / 'processed' / 'tool_properties.csv'
        if args.recompute_properties or not cache.exists():
            print('Computing the 25 properties for every antibody (about a minute)...')
        props = load_or_compute_properties(inputs_all, cache, recompute=args.recompute_properties)

    tables = {}
    for setup in chosen:
        if setup == 'tools_only':
            rules = load_cutoffs(root / 'config' / 'baseline_rules.json')['assays']
            if set(rules) != set(ASSAYS):
                raise ValueError('the assays in baseline_rules.json do not match the assays in label_cutoffs.json')
            scores = tools_only.scores(props, rules)
        elif setup == 'claude_no_tools':
            scores = claude_no_tools.scores(inputs, dirs[setup])
        else:
            scores = claude_chooses_rules.scores(props, dirs[setup])
        scores = scores.loc[inputs['antibody_id'], list(ASSAYS)]
        tables[setup] = score_setup(scores, labels, fraction)

    out_dir.mkdir(parents=True, exist_ok=True)
    for setup, table in tables.items():
        table.reset_index().to_csv(out_dir / f'{setup}_score_results.csv', index=False)
    named = {SETUPS[s]: t for s, t in tables.items()}
    build_comparison(named).reset_index().to_csv(out_dir / 'comparison.csv', index=False)
    plot_confusion_matrices(named, f'Predicted versus actual, all {len(ASSAYS)} assays added together (top {fraction:.0%} flagged)',
                            out_dir / 'confusion_matrices.png')

    mode = f'run Claude ({model_id})' if client is not None else 'replay (no AWS calls)'
    model_lines = [f'{SETUPS[s]}: {dirs[s].parent.name}' for s in claude_chosen]
    summarise(mode, model_lines, named, fraction, out_dir)
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        return run(args)
    except (cc.ClaudeUnavailable, cc.ClaudeCallError, FileNotFoundError, ValueError) as e:
        print(f'error: {e}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
