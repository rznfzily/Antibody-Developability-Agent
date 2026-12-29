"""The ten assays in plain words, as Claude is told about them (name, what a risky result means)."""

ASSAYS: dict[str, tuple[str, str]] = {
    'hic_rt': ('Hydrophobicity (HIC retention time)',
               'How water-avoiding the antibody surface is. A longer retention time means a stickier, more hydrophobic surface and higher risk.'),
    'smac_rt': ('Nonspecific binding (SMAC retention time)',
                'Tendency to stick to surfaces nonspecifically. A longer retention time means higher risk.'),
    'acsins_ph7_4': ('Self-association at pH 7.4 (AC-SINS, PBS buffer)',
                     'Tendency of antibody molecules to stick to each other, which can raise viscosity at high concentration. A larger shift means higher risk.'),
    'acsins_ph6_0': ('Self-association at pH 6.0 (AC-SINS, histidine and arginine buffer)',
                     'The same self-association measure in a pH 6.0 formulation buffer. A larger shift means higher risk.'),
    'sec_monomer': ('Aggregation (SEC percent monomer)',
                    'The share of molecules that stay as single intact units. A lower percentage means more aggregation and higher risk.'),
    'tm1': ('First melting temperature (nanoDSF, full antibody)',
            'Temperature of the first unfolding event. A lower temperature means lower stability and higher risk.'),
    'tonset': ('Onset of unfolding (nanoDSF, full antibody)',
               'Temperature at which unfolding starts. A lower temperature means lower stability and higher risk.'),
    'tm2': ('Second melting temperature (nanoDSF, full antibody)',
            'Temperature of the second unfolding event. A lower temperature means lower stability and higher risk.'),
    'polyreactivity_cho': ('Polyreactivity against CHO cell proteins',
                           'Tendency to bind unrelated cell proteins. A higher score means higher risk.'),
    'polyreactivity_ova': ('Polyreactivity against ovalbumin',
                           'Tendency to bind an unrelated protein. A higher score means higher risk.'),
}
