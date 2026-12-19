import {
  Ban,
  BarChart2,
  BookOpen,
  CircleDashed,
  Database,
  GitMerge,
  Loader2,
  RotateCcw,
  Search,
  ShieldAlert,
  Wrench,
  X,
  XCircle,
} from "lucide-react";
import type { ComponentType, SVGProps } from "react";
import type { TraceRowStatus } from "@veupathdb/assistant-client";

import { TransformIcon } from "@/features/strategy/graph/components/TransformIcon";
import { StatusCheckIcon } from "@/lib/components/StatusCheckIcon";
import { WarningSignIcon } from "@/lib/components/WarningSignIcon";

import type { TimelineNodeTone } from "./TimelineRow";
import type { ShownStatus } from "./workLines";

export interface TraceGlyph {
  Icon: ComponentType<SVGProps<SVGSVGElement>>;
  className: string;
  label?: string;
}

/**
 * One glyph per row status. A call that found nothing and a call that found
 * something never read the same, so the silent zero stays visible.
 */
export const TRACE_GLYPHS: Record<TraceRowStatus, TraceGlyph> = {
  running: { Icon: Loader2, className: "animate-spin text-primary" },
  ok: { Icon: StatusCheckIcon, className: "text-success" },
  empty: { Icon: WarningSignIcon, className: "text-warning" },
  warn: { Icon: WarningSignIcon, className: "text-warning" },
  error: { Icon: X, className: "text-destructive" },
  corrected: { Icon: RotateCcw, className: "text-foreground/75" },
  denied: { Icon: Ban, className: "text-muted-foreground" },
  "awaiting-approval": { Icon: ShieldAlert, className: "text-warning" },
  stopped: { Icon: CircleDashed, className: "text-muted-foreground" },
};

export const WORK_STATUS_GLYPHS: Record<ShownStatus, TraceGlyph> = {
  running: { Icon: Loader2, className: "animate-spin text-primary", label: "Running" },
  waiting: { Icon: Loader2, className: "animate-spin text-warning", label: "Waiting" },
  ok: { Icon: Wrench, className: "text-foreground/65", label: "Done" },
  empty: { Icon: WarningSignIcon, className: "text-warning", label: "No results" },
  warn: { Icon: WarningSignIcon, className: "text-warning", label: "Warning" },
  corrected: { Icon: RotateCcw, className: "text-foreground/75", label: "Retried" },
  failed: { Icon: XCircle, className: "text-destructive", label: "Failed" },
  declined: { Icon: Ban, className: "text-warning", label: "Declined" },
  stopped: { Icon: CircleDashed, className: "text-muted-foreground", label: "Stopped" },
};

const SEARCH_TOOLS = new Set([
  "probe_search",
  "search_for_searches",
  "get_search_overview",
  "get_parameter_options",
  "lookup_phyletic_codes",
  "write_phyletic_expression",
  "read_experiment",
  "count_search",
  "genes_in_search",
]);

const STRATEGY_TOOLS = new Set([
  "combine_drafts",
  "commit_strategy",
  "build_strategy",
  "check_strategy",
  "undo_last_change",
  "suggest_next_steps",
  "get_strategy",
  "get_live_strategy_state",
  "clear_strategy",
  "delete_step",
  "insert_saved_strategy",
  "add_step_filter",
  "update_combine_operator",
  "update_leaf_params",
  "update_step_metadata",
  "map_orthologs",
]);

const LITERATURE_TOOLS = new Set([
  "research_web_search",
  "research_literature_search",
  "research_read_paper",
  "propose_readings",
]);

const ANALYSIS_TOOLS = new Set([
  "count_by_column",
  "compare_variants_scored",
  "diff_steps",
  "build_control_set",
  "separate_controls",
  "adopt_separating_strategy",
  "run_control_tests_on_step",
  "optimize_search_parameters",
  "run_enrichment",
  "search_studies",
  "describe_study",
  "open_study_analysis",
  "read_study_filter_sheet",
  "set_study_filters",
  "preview_study_subset",
  "run_study_comparison",
  "export_study_subset",
  "export_de_genes",
  "create_study_step",
  "ask_study_cut",
  "read_study_statistics",
  "run_study_pca",
]);

type WorkCategory = "search" | "strategy" | "literature" | "analysis" | "data";

function toolCategory(toolNames: readonly string[]): WorkCategory | null {
  for (const name of toolNames) {
    if (SEARCH_TOOLS.has(name)) return "search";
    if (STRATEGY_TOOLS.has(name)) return "strategy";
    if (LITERATURE_TOOLS.has(name)) return "literature";
    if (ANALYSIS_TOOLS.has(name)) return "analysis";
    if (name !== "") return "data";
  }
  return null;
}

export function WorkCategoryIcon({
  toolNames,
  className,
}: {
  toolNames: readonly string[];
  className?: string;
}) {
  if (toolNames.includes("map_orthologs")) {
    return <TransformIcon width={16} />;
  }
  switch (toolCategory(toolNames)) {
    case "search":
      return <Search aria-hidden className={className} />;
    case "strategy":
      return <GitMerge aria-hidden className={className} />;
    case "literature":
      return <BookOpen aria-hidden className={className} />;
    case "analysis":
      return <BarChart2 aria-hidden className={className} />;
    case "data":
      return <Database aria-hidden className={className} />;
    case null:
      return <Wrench aria-hidden className={className} />;
  }
}

export interface LineTone {
  mark: string;
  text: string;
  result: string;
  pill: string;
}

const PLAIN = "text-foreground";
const READABLE = "text-foreground/80";
const MUTED = "text-muted-foreground";
const NEUTRAL_PILL = "bg-muted text-foreground/80";
const WARN_PILL = "bg-warning/15 text-warning";
const ERROR_PILL = "bg-destructive/15 text-destructive";

export const LINE_TONES: Record<ShownStatus, LineTone> = {
  running: {
    mark: "animate-pulse text-primary",
    text: PLAIN,
    result: READABLE,
    pill: NEUTRAL_PILL,
  },
  waiting: {
    mark: "animate-pulse text-warning",
    text: PLAIN,
    result: READABLE,
    pill: WARN_PILL,
  },
  ok: { mark: "text-foreground/65", text: PLAIN, result: READABLE, pill: NEUTRAL_PILL },
  empty: { mark: "text-warning", text: PLAIN, result: "text-warning", pill: WARN_PILL },
  warn: { mark: "text-warning", text: PLAIN, result: "text-warning", pill: WARN_PILL },
  corrected: {
    mark: "text-foreground/75",
    text: PLAIN,
    result: READABLE,
    pill: NEUTRAL_PILL,
  },
  failed: {
    mark: "text-destructive",
    text: "text-destructive",
    result: "text-destructive",
    pill: ERROR_PILL,
  },
  declined: {
    mark: "text-warning",
    text: "text-warning",
    result: "text-warning",
    pill: WARN_PILL,
  },
  stopped: { mark: MUTED, text: MUTED, result: MUTED, pill: NEUTRAL_PILL },
};

export const TIMELINE_TONES: Record<ShownStatus, TimelineNodeTone> = {
  running: "running",
  waiting: "waiting",
  ok: "neutral",
  empty: "warn",
  warn: "warn",
  corrected: "muted",
  failed: "failed",
  declined: "warn",
  stopped: "muted",
};
