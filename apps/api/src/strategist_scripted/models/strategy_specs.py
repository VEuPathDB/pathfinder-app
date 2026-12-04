"""The canned specs the build arcs frame, each on the values of its own site.

A search the site's seeds run carries the values the seed ran it with; a
search no seed runs falls back to the site's own organism search.
"""

from __future__ import annotations

TAXON = "GenesByTaxon"
SIGNAL_PEPTIDE = "GenesWithSignalPeptide"
GENE_MODEL = "GenesByGeneModelChars"
TM_DOMAINS = "GenesByTransmembraneDomains"
ORTHOLOGS = "GenesByOrthologs"
GO_TERM = "GenesByGoTerm"
GENE_TYPE = "GenesByGeneType"
GO_CONCEPT = "structural constituent of ribosome"

# The transmembrane ranges the standard flows state.
TM_RANGE = ("2", "99")
ZERO_TM_RANGE = ("99", "99")
RELAXED_MIN_TM = "15"
EDITED_MIN_TM = "1"


# The term GO_CONCEPT labels, which every eukaryote genome annotates.
_RIBOSOME_TERM = "GO:0003735"
