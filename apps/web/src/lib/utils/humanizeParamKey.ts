const PARAM_LABELS: Readonly<Record<string, string>> = {
  organism: "Organism",
  organism_select_none: "Organism",
  signalp_version: "SignalP version",
  min_tm: "Min TM domains",
  max_tm: "Max TM domains",
  min_exportpred_score: "Min ExportPred score",
  geneListParam: "Gene set",
  profileset_generic: "Dataset",
  any_or_all: "Sample match",
  protein_coding_only: "Protein coding",
  included_species: "Included species",
  excluded_species: "Excluded species",
  gene_variant_stats: "Variant stats",
  samples_percentile: "Samples",
  min_expression_percentile: "Min percentile",
  max_expression_percentile: "Max percentile",
  text_expression: "Text expression",
};

export function humanizeParamKey(key: string): string {
  const mapped = PARAM_LABELS[key];
  if (mapped !== undefined) return mapped;
  const spaced = key
    .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
    .replace(/_/g, " ")
    .trim();
  if (spaced === "") return key;
  return spaced.charAt(0).toUpperCase() + spaced.slice(1).toLowerCase();
}
