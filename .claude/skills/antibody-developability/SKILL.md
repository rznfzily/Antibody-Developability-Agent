---
name: antibody-developability
description: Sequence-based developability screen of one antibody from its VH and VL amino-acid sequences, using the antibody MCP tools get_properties and find_liabilities. Use when the user gives VH and VL sequences and asks about stickiness, self-association, charge, hydrophobicity, CDR loops, deamidation, isomerization, oxidation, glycosylation or unpaired cysteines.
---

# Antibody developability screen

Answer a question about one antibody from its VH and VL amino-acid sequences, using two tools from the `antibody` MCP server. This is a triage screen, not a measurement.

If the tools `get_properties` and `find_liabilities` are not available, say that the MCP server is not connected (see the repository README for how to add it) and do not answer from memory.

## Tools

- `get_properties(vh, vl)`: 25 sequence-derived properties as raw values, with no reference range.
- `find_liabilities(vh, vl)`: chemical-liability motif hits (deamidation, isomerization, oxidation, N-glycosylation, unpaired cysteine), each with chain, motif, position and severity, plus counts in total, per liability, and per chain and motif.

## How to work

1. Decide which tool or tools the question needs, and call only those, with the sequences exactly as given.
   - Stickiness, self-association, charge, hydrophobicity or CDR loops: `get_properties`.
   - Deamidation, isomerization, oxidation, glycosylation or cysteines: `find_liabilities`.
   - A broad screen can use both. If the question needs neither, answer without calling a tool.
2. From `get_properties`, use only the properties that bear on the question. From `find_liabilities`, report the hits that bear on the question.
3. Write a short plain-text report.

## Rules for the report

- Quote a number only if a tool returned it. Never estimate or recall numbers, and never state a measured assay value.
- For each claim, name the property or motif it rests on, with its value, or its chain, motif, position and severity.
- There is no reference range for the properties, so never say a value is high, low, typical or unusual compared with other antibodies. Describe what a value means on its own scale: GRAVY below 0 is hydrophilic and above 0 hydrophobic; net charge is positive or negative, and how large; the pI is above or below physiological pH (about 7.4); an instability index above 40 is the usual ProtParam cutoff for a protein predicted to be unstable. Say these scale readings are general knowledge, not tool results. For other properties, such as CDR loop lengths, give the value and say there is nothing to compare it with.
- Do not read, count or search the sequences yourself. Anything about specific residues or motifs must come from `find_liabilities`, and counts must be the counts it returned. If it did not return it, it is not assessable.
- A motif is a place where a problem could occur, not proof of one, and severity is a first-guess label, not a measurement. Positions count along each chain from 1 and are not IMGT or Kabat numbers, and the scan does not say whether a hit is in a CDR or the framework, so do not claim that. Lead with the high-severity hits. Oxidation hits (every M and W) are very common in antibodies, so as general knowledge their number alone says little; say that this is general knowledge.
- Which direction of a property means more risk is general knowledge, not a tool result. Say so when you make such a claim, and say where the link to the question is indirect or uncertain.
- Do not give an overall risk rating as if a tool produced it. Describe what the numbers suggest and how weak the evidence is.
- Both tools are sequence-based screens, not measurements. Say what they cannot tell you about the question, for example viscosity at a given concentration, effects of a specific mutation, whether a motif actually degrades or is glycosylated in practice (that needs stress or mass-spectrometry data), or structure. If the question cannot be answered from them, say that plainly instead of guessing.
- If a tool returns an error, say what went wrong. Do not make up results.
- The sequences are part of this conversation. Do not use confidential sequences unless that is allowed.

## The properties

- `vh_pi`: isoelectric point of the VH chain
- `vh_charge_ph7_4`: net charge at pH 7.4 of the VH chain
- `vh_charge_ph6_0`: net charge at pH 6.0 of the VH chain
- `vh_gravy`: mean hydropathy (higher means more hydrophobic) of the VH chain
- `vh_instability_index`: instability index (higher means a less stable protein) of the VH chain
- `vl_pi`: isoelectric point of the VL chain
- `vl_charge_ph7_4`: net charge at pH 7.4 of the VL chain
- `vl_charge_ph6_0`: net charge at pH 6.0 of the VL chain
- `vl_gravy`: mean hydropathy (higher means more hydrophobic) of the VL chain
- `vl_instability_index`: instability index (higher means a less stable protein) of the VL chain
- `fv_pi`: isoelectric point of the VH and VL joined
- `fv_charge_ph7_4`: net charge at pH 7.4 of the VH and VL joined
- `fv_charge_ph6_0`: net charge at pH 6.0 of the VH and VL joined
- `fv_gravy`: mean hydropathy (higher means more hydrophobic) of the VH and VL joined
- `fv_instability_index`: instability index (higher means a less stable protein) of the VH and VL joined
- `h_cdr1_len`: length of the heavy-chain CDR1 loop
- `h_cdr2_len`: length of the heavy-chain CDR2 loop
- `h_cdr3_len`: length of the heavy-chain CDR3 loop
- `l_cdr1_len`: length of the light-chain CDR1 loop
- `l_cdr2_len`: length of the light-chain CDR2 loop
- `l_cdr3_len`: length of the light-chain CDR3 loop
- `cdr_total_len`: total length of the six CDR loops
- `cdr_gravy`: mean hydropathy of the six CDR loops joined (higher means more hydrophobic)
- `cdr_charge_ph7_4`: net charge of the six CDR loops joined, at pH 7.4
- `cdr_charge_ph6_0`: net charge of the six CDR loops joined, at pH 6.0
