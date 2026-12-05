import { DataEdaAnalysisState } from "./parts/DataEdaAnalysisState";
import { DataFacts } from "./parts/DataFacts";
import { DataResearchSources } from "./parts/DataResearchSources";
import { DataStrategyLink } from "./parts/DataStrategyLink";
import { DataStrategyMeta } from "./parts/DataStrategyMeta";
import type { DataPartComponentMap } from "./dataPartComponentMap";

export const SUMMARY_KINDS = [
  "data-facts",
  "data-strategy-link",
  "data-strategy-meta",
  "data-research.sources",
  "data-eda.analysis-state",
] as const;

export type SummaryKind = (typeof SUMMARY_KINDS)[number];

export const summaryComponents: DataPartComponentMap<SummaryKind> = {
  "data-facts": DataFacts,
  "data-strategy-link": DataStrategyLink,
  "data-strategy-meta": DataStrategyMeta,
  "data-research.sources": DataResearchSources,
  "data-eda.analysis-state": DataEdaAnalysisState,
};

export const SECTION_TITLES: Record<SummaryKind, string> = {
  "data-facts": "Strategy",
  "data-strategy-link": "Strategy",
  "data-strategy-meta": "Strategy",
  "data-research.sources": "Sources",
  "data-eda.analysis-state": "Analysis",
};

export const LATEST_ONLY: ReadonlySet<SummaryKind> = new Set([
  "data-strategy-link",
  "data-strategy-meta",
  "data-eda.analysis-state",
]);

export const FULL_WIDTH: ReadonlySet<SummaryKind> = new Set(["data-facts"]);

export function isSummaryKind(kind: string): kind is SummaryKind {
  return (SUMMARY_KINDS as readonly string[]).includes(kind);
}
