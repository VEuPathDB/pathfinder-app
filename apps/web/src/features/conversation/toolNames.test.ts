import { describe, expect, it } from "vitest";

import {
  TOOL_APPROVAL_PROMPTS,
  TOOL_LABELS,
  approvalPromptFor,
  humanizeToolName,
} from "./toolNames";

const INTERNAL = /\b(EDA|WDK|FRAME|BUILD|VERIFY|Frame|Ledger|Lead|sub-agent)\b/;

/**
 * Every tool an agent of this application can call: the backend registry the api
 * suite enumerates in
 * `apps/api/src/strategist/tests/unit/ai/tools/test_tool_summaries.py::_registered`,
 * and the tools only the single agent holds.
 */
const REGISTERED = [
  "add_step_filter",
  "adopt_separating_strategy",
  "apply_operations",
  "ask_to_read_the_account",
  "audit_gene_evidence",
  "audit_gene_length",
  "audit_gene_split",
  "audit_genome_provenance",
  "audit_intron_support",
  "audit_pseudogene_anatomy",
  "audit_pseudogene_call",
  "audit_selenoprotein_end",
  "audit_strain_model",
  "browse_search_categories",
  "build_control_set",
  "build_phyletic_expression",
  "build_strategy",
  "check_strategy",
  "check_study_step",
  "clear_strategy",
  "compare_search_variants",
  "compare_variants_scored",
  "consult_user",
  "count_by_column",
  "create_eda_step",
  "delete_note",
  "delete_step",
  "describe_eda_study",
  "describe_site",
  "drop_criterion",
  "edit_strategy",
  "export_gene_set",
  "frame_problem",
  "get_ai_expression_summary",
  "get_download_url",
  "get_estimated_size",
  "get_live_strategy_state",
  "get_parameter_options",
  "get_record_types",
  "get_sample_records",
  "get_search_overview",
  "get_strategy",
  "insert_saved_strategy",
  "list_audit_findings",
  "list_audit_runs",
  "list_control_sets",
  "list_gene_sets",
  "list_my_threads",
  "list_notes",
  "list_saved_strategies",
  "list_searches",
  "list_transforms",
  "list_veupathdb_sites",
  "lookup_gene_records",
  "lookup_phyletic_codes",
  "note",
  "open_eda_analysis",
  "optimize_search_parameters",
  "pin_note",
  "plan_gene_model_audit",
  "preview_eda_subset",
  "promote_to_memory",
  "propose_changes",
  "rate_with_interval",
  "read_audit_findings",
  "read_audit_run",
  "read_control_set",
  "read_experiment",
  "read_gene_ids_from_gene_set",
  "read_gene_ids_from_strategy",
  "read_gene_set",
  "read_ledger_section",
  "read_my_strategies",
  "read_my_thread",
  "read_note",
  "record_gene_model_verdicts",
  "recover_failed_steps",
  "remember",
  "rename_strategy",
  "replace_subtree",
  "request_search_inspection",
  "research_literature_search",
  "research_web_search",
  "resolve_gene_ids_to_records",
  "review_audit_run",
  "run_control_tests_on_search",
  "run_control_tests_on_step",
  "run_eda_compute",
  "save_gene_set",
  "search_eda_studies",
  "search_example_plans",
  "search_for_searches",
  "search_memory",
  "search_notes",
  "separate_controls",
  "set_criterion",
  "set_eda_filters",
  "set_structure",
  "start_gene_model_audit",
  "suggest_next_steps",
  "think",
  "undo_last_change",
  "unpin_note",
  "update_combine_operator",
  "update_leaf_params",
  "update_note",
  "update_step_metadata",
  "use_control_set",
  "verify_strategy",
  "write_phyletic_expression",
];

describe("humanizeToolName", () => {
  it("maps the study tools to the verbs the glossary names", () => {
    expect(humanizeToolName("search_eda_studies")).toBe("Find studies");
    expect(humanizeToolName("describe_eda_study")).toBe("Read study");
    expect(humanizeToolName("open_eda_analysis")).toBe("Open study");
    expect(humanizeToolName("set_eda_filters")).toBe("Filter samples");
    expect(humanizeToolName("preview_eda_subset")).toBe("Preview samples");
    expect(humanizeToolName("run_eda_compute")).toBe("Run differential expression");
    expect(humanizeToolName("create_eda_step")).toBe("Add study step");
  });

  it("maps the phase tools without naming a phase", () => {
    expect(humanizeToolName("frame_problem")).toBe("Plan the searches");
    expect(humanizeToolName("build_strategy")).toBe("Build the strategy");
    expect(humanizeToolName("verify_strategy")).toBe("Check the strategy");
    expect(humanizeToolName("recover_failed_steps")).toBe("Repair steps");
    expect(humanizeToolName("read_ledger_section")).toBe("Read progress");
    expect(humanizeToolName("set_criterion")).toBe("Choose a search");
    expect(humanizeToolName("run_control_tests_on_step")).toBe("Run control tests");
    expect(humanizeToolName("consult_user")).toBe("Ask you");
  });

  it("names the two gene-set tools by what they do", () => {
    expect(humanizeToolName("save_gene_set")).toBe("Save gene set");
    expect(humanizeToolName("list_gene_sets")).toBe("List gene sets");
  });

  it("names the two control reads by what they return", () => {
    expect(humanizeToolName("read_gene_ids_from_gene_set")).toBe(
      "Gene ids from gene set",
    );
    expect(humanizeToolName("read_gene_ids_from_strategy")).toBe(
      "Gene ids from strategy",
    );
  });

  it("names the rename by what it does", () => {
    expect(humanizeToolName("rename_strategy")).toBe("Rename strategy");
  });

  it("names the OrthoMCL expression builder by what it builds", () => {
    expect(humanizeToolName("build_phyletic_expression")).toBe(
      "Build a phyletic pattern",
    );
  });

  it("says an experiment it reads belongs to another site", () => {
    expect(humanizeToolName("read_experiment")).toBe("Read another site's experiment");
  });

  it("names the audit tools by what they do", () => {
    expect(humanizeToolName("start_gene_model_audit")).toBe("Start an audit");
    expect(humanizeToolName("read_audit_findings")).toBe("Read audit findings");
    expect(humanizeToolName("audit_intron_support")).toBe("Check intron support");
  });

  it("never falls back for a name the backend registers", () => {
    const unmapped = REGISTERED.filter((name) => TOOL_LABELS[name] === undefined);
    expect(unmapped).toEqual([]);
  });

  it("labels no name the backend does not register", () => {
    const stale = Object.keys(TOOL_LABELS).filter((name) => !REGISTERED.includes(name));
    expect(stale).toEqual([]);
  });

  it("lists no label that names an internal word", () => {
    for (const label of Object.values(TOOL_LABELS)) {
      expect(INTERNAL.test(label), label).toBe(false);
    }
  });

  it("title-cases the deleted present_decision tool (no longer mapped)", () => {
    expect(humanizeToolName("present_decision")).toBe("Present decision");
  });

  it("title-cases unknown snake_case names", () => {
    expect(humanizeToolName("some_new_tool")).toBe("Some new tool");
  });

  it("strips a leading tool- prefix", () => {
    expect(humanizeToolName("tool-some_new_tool")).toBe("Some new tool");
  });
});

describe("approvalPromptFor", () => {
  it("asks about a deletion by naming what the deletion removes", () => {
    expect(approvalPromptFor("clear_strategy")).toBe(
      "Clear the strategy? This removes every step from this conversation and from VEuPathDB.",
    );
  });

  it("falls back to the label plus the standing sentence", () => {
    expect(approvalPromptFor("optimize_search_parameters")).toBe(
      "Optimize parameters needs your approval before it runs.",
    );
    expect(approvalPromptFor("some_new_tool")).toBe(
      "Some new tool needs your approval before it runs.",
    );
  });

  it("asks for a separation run by naming what it measures and how long", () => {
    expect(approvalPromptFor("separate_controls")).toBe(
      "Run the separation? It measures candidate searches against your controls " +
        "on the site and takes about five minutes.",
    );
  });

  it("asks a removal in the words the api wrote from the live strategy", () => {
    const asked =
      "Replace step 'Transform by Orthology' (GenesByOrthologs, 142 genes) and the steps under it?";
    expect(approvalPromptFor("replace_subtree", asked)).toBe(asked);
    expect(
      approvalPromptFor("delete_step", "Delete step 'Intersect' (116 genes)?"),
    ).toBe("Delete step 'Intersect' (116 genes)?");
    expect(approvalPromptFor("replace_subtree")).toBe(
      "Replace part of a strategy needs your approval before it runs.",
    );
  });

  it("asks to keep a preference in the words the api wrote", () => {
    const asked =
      "Remember in your later conversations: Default organism: Always use Plasmodium falciparum 3D7?";
    expect(approvalPromptFor("remember", asked)).toBe(asked);
    expect(approvalPromptFor("remember")).toBe(
      "Remember this preference in your later conversations?",
    );
  });

  it("asks a whole-strategy replacement in the words the api wrote", () => {
    const asked = "Replace the current strategy (3 steps, 120 genes) with a new one?";
    expect(approvalPromptFor("build_strategy", asked)).toBe(asked);
    expect(approvalPromptFor("insert_saved_strategy", asked)).toBe(asked);
  });

  it("asks an audit start in the words the api wrote", () => {
    expect(approvalPromptFor("start_gene_model_audit", "Start this audit?")).toBe(
      "Start this audit?",
    );
  });

  it("names no internal word in any bespoke prompt", () => {
    for (const prompt of Object.values(TOOL_APPROVAL_PROMPTS)) {
      expect(INTERNAL.test(prompt), prompt).toBe(false);
    }
  });
});
