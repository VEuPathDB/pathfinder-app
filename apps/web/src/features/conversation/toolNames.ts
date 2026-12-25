export const TOOL_LABELS: Record<string, string> = {
  // Searches
  consult_user: "Ask you",
  search_for_searches: "Find searches",
  get_search_overview: "Read searches",
  probe_search: "Check searches",
  combine_drafts: "Combine steps",
  diff_steps: "Compare gene sets",
  commit_strategy: "Save strategy",
  commit_gene_list: "Save gene list as strategy",
  list_columns: "List columns",
  read_records: "Read records",
  count_search: "Count a search",
  genes_in_search: "Genes in a search",
  propose_readings: "Propose readings",
  // Catalog
  get_parameter_options: "Read parameter options",
  lookup_phyletic_codes: "Look up phyletic codes",
  write_phyletic_expression: "Write a phyletic pattern",
  read_experiment: "Read another site's experiment",
  // Studies
  search_studies: "Find studies",
  describe_study: "Read study",
  open_study_analysis: "Open study",
  read_study_filter_sheet: "Read study filters",
  set_study_filters: "Filter samples",
  preview_study_subset: "Preview samples",
  run_study_comparison: "Run differential expression",
  export_study_subset: "Export study subset",
  export_de_genes: "Export DE genes",
  create_study_step: "Add study step",
  ask_study_cut: "Ask about the cut",
  read_study_statistics: "Read study statistics",
  run_study_pca: "Run PCA",
  // Comparisons and controls
  count_by_column: "Count by column",
  compare_variants_scored: "Score variants",
  build_control_set: "Build control set",
  list_control_sets: "List control sets",
  read_control_set: "Read control set",
  use_control_set: "Use control set",
  read_gene_ids_from_gene_set: "Gene ids from gene set",
  read_gene_ids_from_strategy: "Gene ids from strategy",
  separate_controls: "Separate the controls",
  adopt_separating_strategy: "Build the measured strategy",
  // Strategy
  build_strategy: "Build the strategy",
  check_strategy: "Check the strategy",
  undo_last_change: "Undo the last change",
  suggest_next_steps: "Suggest next steps",
  suggest_questions: "Suggest questions",
  get_strategy: "Read the strategy",
  get_live_strategy_state: "Read the strategy",
  clear_strategy: "Clear strategy",
  delete_step: "Delete step",
  insert_saved_strategy: "Insert saved strategy",
  add_step_filter: "Add filter step",
  update_combine_operator: "Change how steps combine",
  update_leaf_params: "Update parameters",
  update_step_metadata: "Rename step",
  map_orthologs: "Map orthologs",
  // Results and gene sets
  save_gene_set: "Save gene set",
  list_gene_sets: "List gene sets",
  export_result: "Export a file",
  read_genes: "Read genes",
  read_genomic_locus: "Read genomic locus",
  survey_genomic_tracks: "Survey genomic tracks",
  // Durable jobs
  run_control_tests_on_step: "Run control tests",
  optimize_search_parameters: "Optimize parameters",
  run_enrichment: "Run enrichment",
  // Memory
  search_memory: "Search memory",
  remember: "Remember",
  forget_memory: "Forget memory",
  ask_to_read_the_account: "Ask to read your account",
  read_my_strategies: "Read your strategies",
  list_my_threads: "List your conversations",
  read_my_thread: "Read a conversation",
  read_gene_set: "Read a gene set",
  // Gene model audits
  plan_gene_model_audit: "Plan an audit",
  start_gene_model_audit: "Start an audit",
  list_audit_runs: "List audits",
  read_audit_run: "Read an audit",
  review_audit_run: "Review an audit",
  list_audit_findings: "List audit findings",
  read_audit_findings: "Read audit findings",
  record_gene_model_verdicts: "Record gene model verdicts",
  rate_with_interval: "Rate with interval",
  audit_gene_length: "Check gene length",
  audit_gene_split: "Check a split gene",
  audit_strain_model: "Check a strain model",
  audit_pseudogene_call: "Check a pseudogene call",
  audit_pseudogene_anatomy: "Read a pseudogene's break",
  audit_selenoprotein_end: "Check a selenoprotein end",
  audit_intron_support: "Check intron support",
  audit_gene_evidence: "Read a gene's evidence",
  audit_genome_provenance: "Read a genome's source",
  // Research, served by the research tool source
  research_web_search: "Web search",
  research_literature_search: "Literature search",
  research_read_paper: "Read paper",
};

/**
 * Render-ready label for a tool name shown anywhere in the UI (tool cards,
 * trace rows, task cards, approval prompts). Every registered tool is listed
 * above; the Title-case fallback covers a name only this build has retired.
 */
export function humanizeToolName(name: string): string {
  const known = TOOL_LABELS[name];
  if (known !== undefined) return known;
  const spaced = name.replace(/^tool-/, "").replace(/_/g, " ");
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}

/**
 * The whole sentence an approval card asks. A call that destroys work names
 * what it destroys; everything else reads as the standing sentence.
 */
export const TOOL_APPROVAL_PROMPTS: Record<string, string> = {
  clear_strategy:
    "Clear the strategy? This removes every step from this conversation and from VEuPathDB.",
  separate_controls:
    "Run the separation? It measures candidate searches against your controls " +
    "on the site and takes about five minutes.",
  remember: "Remember this preference in your later conversations?",
};

/**
 * The approvals whose question the api writes from the live strategy, as a
 * summary line of the call each time it asks.
 */
const ASKED_BY_THE_API: ReadonlySet<string> = new Set([
  "build_strategy",
  "commit_gene_list",
  "insert_saved_strategy",
  "delete_step",
  "remember",
  "start_gene_model_audit",
]);

/** The line that names what one call acts on, when the api wrote one for it. */
export function approvalSubjectFor(name: string, asked: string | null): string | null {
  return ASKED_BY_THE_API.has(name) ? asked : null;
}

/** The approval question for one tool call, ready to render. */
export function approvalPromptFor(name: string, asked: string | null = null): string {
  const subject = approvalSubjectFor(name, asked);
  if (subject !== null) return subject;
  const bespoke = TOOL_APPROVAL_PROMPTS[name];
  if (bespoke !== undefined) return bespoke;
  return `${humanizeToolName(name)} needs your approval before it runs.`;
}
