# Antibody Developability Triage: an evaluation harness

Can sequence-derived properties, or Claude's judgement about them, flag antibodies that go on to do badly in real developability assays?

This repo scores three setups against measured assay data for 246 antibodies (GDPa1, ten assays). It is a triage screen, not a measurement. The main result is modest: all three setups flag risky antibodies only a little more often than flagging at random would (see [Results](#results)). The value of the project is the evaluation, which is built so that the comparison is hard to fool.

Also included: a tool-using agent that answers a question about one antibody (see [Ask the agent](#ask-the-agent)). The same tools are also available as an MCP server with a `SKILL.md` for Claude Code (see [Use it from Claude Code](#use-it-from-claude-code)). See [Next steps](#next-steps).

![What the project does: an agent that calls two sequence tools and writes a report, and an evaluation of the sequence properties against ten measured assays](docs/what_it_does.png)

## The three setups

Every setup sees only the VH and VL amino-acid sequences, or numbers computed from them. None sees assay values, antibody names or the label cutoffs.

| Setup | What it does | Uses an LLM |
|---|---|---|
| Tools only | A fixed rule per assay: one sequence property, with the direction that means higher risk
| Claude, no tools | For each antibody, Claude reads the sequences and gives a 0-100 risk score for each assay.
| Claude chooses rules | Once per assay, Claude picks 1 to 3 properties and a direction. Code then scores every antibody with that rule. Claude never sees an antibody. 

The properties are 25 numbers computed from VH and VL with Biopython and abnumber.

## Data and labels

- **Data:** GDPa1 (Ginkgo), 246 antibodies, ten assays: HIC and SMAC retention time, AC-SINS self-association at pH 7.4 and 6.0, SEC percent monomer, three nanoDSF melting measures (`tm1`, `tonset`, `tm2`), and polyreactivity against CHO proteins and ovalbumin. 
- **Labels:** an antibody is "risky" for an assay if its measured value is at or beyond the 90th percentile on the bad end, taken within this dataset. That gives about 20 to 26 risky antibodies per assay. These are relative labels, not absolute developability thresholds.
- **Flags:** for each setup and assay, an antibody is flagged if its score is at or above the 90th percentile of that setup's scores. There is deliberately no tie rule.

## Results

Cells show `caught / flagged (precision)`: of the antibodies flagged, how many were truly risky. Random flagging would give a precision of about 0.10, because 10.3% of pairs are risky.

| Assay | Truly risky | Tools only | Claude, no tools | Claude chooses rules |
|---|---|---|---|---|
| hic_rt | 25 | 2/25 (0.08) | 25/244 (0.10) | 5/25 (0.20) |
| smac_rt | 25 | 1/25 (0.04) | 25/240 (0.10) | 3/25 (0.12) |
| acsins_ph7_4 | 26 | 10/24 (0.42) | 26/239 (0.11) | 1/25 (0.04) |
| acsins_ph6_0 | 25 | 4/25 (0.16) | 22/214 (0.10) | 5/25 (0.20) |
| sec_monomer | 26 | 5/25 (0.20) | 7/50 (0.14) | 6/25 (0.24) |
| tm1 | 24 | 3/24 (0.12) | 14/136 (0.10) | 2/24 (0.08) |
| tonset | 25 | 2/24 (0.08) | 11/46 (0.24) | 1/24 (0.04) |
| tm2 | 21 | 1/24 (0.04) | 4/29 (0.14) | 2/24 (0.08) |
| polyreactivity_cho | 20 | 2/22 (0.09) | 3/23 (0.13) | 3/21 (0.14) |
| polyreactivity_ova | 20 | 5/22 (0.23) | 3/24 (0.12) | 0/21 (0.00) |
| **All 10 assays** | **237** | **35/240 (0.15)** | **140/1,245 (0.11)** | **28/239 (0.12)** |

Source: `evaluation/results/comparison.csv`. Per-setup tables with recall, specificity and accuracy are in `evaluation/results/*_score_results.csv`, and the pooled predicted-versus-actual matrices are in `evaluation/results/confusion_matrices.png`.

![Predicted versus actual, ten assays pooled](evaluation/results/confusion_matrices.png)

### How to read this

- **All three setups are close to the 0.10 random level.** Tools only is highest overall (0.15), but no confidence interval or significance test has been computed, and each assay has only about 25 truly risky antibodies. Do not read the ranking as established.
- **Compare precision, not recall.** Claude without tools gives many tied scores at the cut, so it flags 1,245 of 2,296 pairs (54%), not 10%. Its recall (0.59) comes from flagging more than half of all pairs and is not comparable with the other setups.
- **The best single result is not a clean test.** Tools only on `acsins_ph7_4` caught 10 of 24 flagged. That rule uses CDR charge, and `evaluation/config/baseline_rules.json` records that exploratory runs had already shown charge and CDR hydrophobicity against the assays before the rules were fixed, so those pairings are not fully blind.
- **The thermal rules are placeholders.** The rules for `tm1`, `tonset` and `tm2` use the instability index of VH and VL joined, added so every assay has a baseline answer. Thermal stability depends mostly on the constant region, which VH and VL do not describe.

## Reproduce

Requires Python 3.11 or later. The code imports the package as `antibody_agent`, so keep this folder named `antibody_agent` and run the commands from the folder that contains it.

```bash
pip install pandas openpyxl matplotlib abnumber Biopython boto3 anthropic python-dotenv
python -m antibody_agent.evaluation
```

This replays the saved Claude replies, needs no AWS, and rewrites the eval results in `evaluation/results/`: the per-setup tables (`*_score_results.csv`), `comparison.csv` (the table in [Results](#results)) and `confusion_matrices.png`. The computed properties are cached in `evaluation/data/processed/tool_properties.csv`, so replay does not number any sequences. Recomputing them (`--recompute-properties`) needs abnumber with ANARCII numbering. Other options: `--setup`, `--limit N`, `--root`.

To ask Claude again, put `MODEL_ID` (a Bedrock model or inference profile ID) in a `.env` file in this folder, set up AWS credentials, and pass `--run-claude`. This makes about 256 Bedrock calls and asks for confirmation first. Find model IDs with `aws bedrock list-inference-profiles`. Never commit `.env`. Live Claude replies from `--run-claude` are written to `evaluation/results/claude_runs/`, and `evaluation/reference_run/` is the read-only record of the run behind the table above.

## Ask the agent

The eval above scores sequence properties over a whole dataset, with the assay values held back. The agent uses the same properties on a single antibody. A user gives VH and VL sequences and a question, and Claude decides which tool to call, picks the properties that bear on the question, and writes a report. Nothing here is scored: the eval's results live in `evaluation/results/`, and the agent's inputs and reports live in `agent/agent_runs/`.

Copy `agent/agent_runs/example_input.txt` to `agent/agent_runs/inputs.txt` and put your sequences and question in it:

```
VH: QVKLQESGAELARPGASVKL...
VL: DIELTQSPASLSASVGETVT...
Question: Is this antibody likely to be sticky or prone to self-association?
```

```bash
python -m antibody_agent.agent
```

The report is printed and also written to `agent/agent_runs/output.txt`, which is overwritten each run. To use other files, pass `--input path/to/file.txt`; the output then goes to `output.txt` in the same folder, or wherever `--output` says. The output file holds the question, the model ID, the report, and the table of numbers the tool returned, so every number in the report can be checked against it. Lines starting with `#` are ignored, a sequence or question can continue on the next lines, and the question is optional (the default is a general screen).

You can also skip the file: `python -m antibody_agent.agent --vh <VH> --vl <VL> "your question"`.

It needs `MODEL_ID` in `.env` and AWS credentials, as for `--run-claude`. **The sequences are sent to Amazon Bedrock**, so do not use confidential sequences unless that is allowed. The repo includes one worked example in `agent/agent_runs/`: `inputs.txt` (the sequences and question) and `output.txt` (the report and the table of numbers the tool returned). Neither holds confidential sequences. If you run the agent on your own sequences, they overwrite these files, so do not commit confidential ones.

How it works:
- **Two tools, and Claude chooses which to call.**
  - `get_properties` computes the 25 properties from the sequences and returns the raw values only. There is no reference range, so the agent reads no dataset files. The prompt tells Claude not to call a value high, low, typical or unusual compared with other antibodies, and to describe values on their own scale instead (GRAVY below 0 is hydrophilic, the sign of the net charge, the pI against pH 7.4, an instability index above 40 as the ProtParam cutoff), labelled as general knowledge.
  - `find_liabilities` (`agent/liabilities.py`) scans for chemical-liability motifs: deamidation (NG, N[STN]), isomerization (DG, D[STD]), oxidation (every M and W), N-glycosylation (N-X-S/T, X not P) and an odd number of cysteines. It returns each hit with chain, position and severity, plus counts (in total, per liability, and per chain and motif, such as how many W in the VH). Severity is a first-guess label from the motif, not a measurement, and positions count along each chain from 1 (not IMGT). It does not say whether a hit is in a CDR or the framework.
  - Bad input comes back to Claude as an error message.
- **The loop** (`agent/agent.py`) is a Bedrock Converse tool-use loop: Claude asks for tools, the code runs them, the results go back, and Claude writes the report. It stops after 6 turns.
- **The prompt** tells Claude to quote only numbers a tool returned, name the property or motif behind each claim, not to read or count the sequences itself, and to say what the tools cannot show, such as viscosity, whether a motif actually degrades in practice, or structure.

What it does not do:
- **It is not scored against assays.** The eval in `evaluation/results/` covers the three setups only. The agent's runs in `agent/agent_runs/` are a few hand-run questions, not a benchmark.
- **Direction-of-risk statements are Claude's general knowledge**, not tool results. The prompt asks Claude to say so, but the statements can still vary between prompt versions.
- **The liability scan is not scored against assays.** None of the ten GDPa1 assays measures chemical degradation, so there is nothing in this dataset to score it against.
- **Claude's reports can contain mistakes, and nothing checks them automatically yet.** The history on one antibody with Claude Haiku 4.5, in hand-run questions: an early version that compared values with the 246 reference antibodies misread the percentiles (calling a value at the 25th percentile "more hydrophobic" than the median, when it is lower) and miscounted tryptophans from the hit list. Adding a direction word to each property and per-chain motif counts fixed both in a re-run. The reference comparison was then removed by design, so the agent needs no dataset files. In the raw-values version the numbers and counts were quoted correctly, but this is one antibody and a handful of runs, not proof.
- **Which direction of a property means more risk is Claude's general knowledge**, not a tool result, and it is not stable. For the same antibody, the positive net charge was called unfavorable in some runs and protective in others, and in the last run the stickiness answer said a positive charge reduces self-association while the general screen said it may increase it. Claude also sometimes gives an overall rating ("unlikely to be sticky") despite the prompt.

## Use it from Claude Code

The same two tools are also available as an MCP server, with a skill that tells Claude how to use them. Claude Code's own model then does the reasoning, so this route needs no AWS and no Bedrock.

1. Install the package so `antibody_agent` can be imported, plus the MCP library: `pip install mcp` (version 2 or later).
2. Register the server, from an environment where `python` is the one you installed into (on Windows, a full path to the environment's `python.exe` also works):

```bash
claude mcp add --transport stdio antibody -- python -m antibody_agent.agent.mcp_server
```

3. Open Claude Code in this repository. The skill in `.claude/skills/antibody-developability/SKILL.md` is picked up from there. Then give it your VH and VL sequences and a question.

How it fits together:
- `agent/tools.py` holds the two tools. The Bedrock agent and the MCP server both call that same code, so they return identical results.
- `agent/mcp_server.py` is the server. It runs over stdio with `python -m antibody_agent.agent.mcp_server`.
- `SKILL.md` is a short rulebook for Claude: which tool suits which question, quote only returned numbers, do not count residues, and say what the tools cannot show. Its rules mirror the agent's prompt.

## Layout

```
properties.py          the 25 sequence properties and their descriptions (used by both parts)
claude_client.py       the only module that talks to Bedrock (used by both parts)
agent/                 the tool-using agent; needs no dataset
  agent.py             the prompt, the loop, the command line
  tools.py             the two tools (shared by the agent and the MCP server)
  mcp_server.py        the MCP server
  liabilities.py       the chemical-liability motif scan
  agent_runs/          example_input.txt, plus the worked example's inputs.txt and output.txt
evaluation/            the eval harness; owns all the data
  run_eval.py          command-line entry point
  labels.py            labels from the frozen cutoffs, with the checksum check
  setups/              tools_only, claude_no_tools, claude_chooses_rules
  scoring.py           flags, per-assay tables, comparison table
  plots.py             the confusion-matrix figure
  config/              frozen label cutoffs and baseline rules
  data/processed/      inputs, outputs, cached properties
  reference_run/       saved Claude replies (read-only record)
  results/             tables and figure
docs/                  what_it_does.png, the overview diagram at the top of this README
.claude/skills/        SKILL.md for Claude Code
```

## Limitations

- One dataset (GDPa1, 246 antibodies) and about 25 risky antibodies per assay, so per-assay numbers are noisy.
- Sequence only: VH and VL, with no constant region, structure or formulation.
- Labels are within-dataset percentiles, so "risky" means worst 10% of this panel.
- One Claude model family. The saved replies sit in a folder named for Claude Haiku 4.5, taken from the `.env` setting at the time. The model was not recorded for the no-tools run when it was made.