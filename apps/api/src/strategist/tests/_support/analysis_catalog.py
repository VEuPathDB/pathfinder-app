"""The site's catalog as the analysis-kind stamp reads it: a search and its query."""

from __future__ import annotations

from veupathdb_mcp.catalog import (
    COMPUTE_QUERY,
    SUBSET_QUERY,
)

DESEQ_SEARCH = "GenesByRNASeqpfal3D7_Pfal3D7_Febrile_temps_RNASeq_ebi_rnaSeq_RSRCDESeq"
WGCNA_SEARCH = (
    "GenesByRNASeqpfal3D7_Pfal3D7_Febrile_temps_RNASeq_ebi_rnaSeq_RSRCWGCNAModules"
)
UNREADABLE_SEARCH = "GenesByNothing"
# The query that declares the analysis parameter and never reads it.
_WGCNA_QUERY = "GenesByWGCNAModule"

# The query each EDA-backed search runs, as the site's catalog lists it.
QUERIES = {
    DESEQ_SEARCH: COMPUTE_QUERY,
    COMPUTE_QUERY: COMPUTE_QUERY,
    SUBSET_QUERY: SUBSET_QUERY,
    WGCNA_SEARCH: _WGCNA_QUERY,
}


# The record type the catalog lists each search under.
RECORD_TYPES = {
    **dict.fromkeys(QUERIES, "transcript"),
    UNREADABLE_SEARCH: "transcript",
}
