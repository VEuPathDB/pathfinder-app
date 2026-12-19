"use client";

import { useAuiState } from "@assistant-ui/react";
import { ChevronRight } from "lucide-react";
import { useState, type ReactElement } from "react";
import type { ResearchSourcesPayload, TurnFacts } from "@strategist/shared";
import { turnFactsSchema } from "@strategist/shared/generated/zod/turnFactsSchema";

import { cn } from "@/lib/utils/cn";
import { countNoun } from "@/lib/utils/countNoun";
import { safeTrim } from "@/lib/utils/safeTrim";

import {
  LATEST_ONLY,
  SECTION_TITLES,
  SUMMARY_KINDS,
  isSummaryKind,
  summaryComponents,
  type SummaryKind,
} from "../content/summaryParts";
import { factsShowAnything } from "../content/parts/DataFacts";
import { dedupeResearchSources } from "../content/parts/DataResearchSources";
import { protocolPart, type StructuralPart } from "../parts";
import { FigureSectionContext } from "./figureSection";

interface Section {
  kind: SummaryKind;
  data: unknown;
}

function drawn(kind: SummaryKind, data: unknown): unknown {
  switch (kind) {
    case "data-facts": {
      const facts = turnFactsSchema.safeParse(data).data;
      return facts !== undefined && factsShowAnything(facts) ? facts : null;
    }
    case "data-research.sources": {
      const payload = data as ResearchSourcesPayload;
      const deduped = dedupeResearchSources(payload.sources ?? []);
      return deduped.length > 0 ? { query: payload.query, sources: deduped } : null;
    }
    case "data-eda.analysis-state":
      return data;
  }
}

function mergedSourcesSection(
  items: readonly ResearchSourcesPayload[],
): Section | null {
  const deduped = dedupeResearchSources(items.flatMap((item) => item.sources ?? []));
  if (deduped.length === 0) return null;
  const query = items.map((item) => safeTrim(item.query)).find((q) => q !== "") ?? "";
  return {
    kind: "data-research.sources",
    data: { query, sources: deduped } satisfies ResearchSourcesPayload,
  };
}

function sectionsOf(content: readonly StructuralPart[]): Section[] {
  const found = new Map<SummaryKind, unknown[]>();
  for (const part of content) {
    const { type, data } = protocolPart(part);
    if (!isSummaryKind(type)) continue;
    const shown = drawn(type, data);
    if (shown === null) continue;
    found.set(type, [...(found.get(type) ?? []), shown]);
  }
  return SUMMARY_KINDS.flatMap((kind) => {
    const all = found.get(kind) ?? [];
    if (kind === "data-research.sources") {
      const merged = mergedSourcesSection(all as ResearchSourcesPayload[]);
      return merged === null ? [] : [merged];
    }
    return (LATEST_ONLY.has(kind) ? all.slice(-1) : all).map((data) => ({
      kind,
      data,
    }));
  });
}

function labelOf(sections: readonly Section[]): string {
  const sourceSection = sections.find(
    (section) => section.kind === "data-research.sources",
  )?.data as ResearchSourcesPayload | undefined;
  const sourceCount = sourceSection?.sources?.length ?? 0;

  if (sections.length === 1 && sections[0]?.kind === "data-research.sources") {
    return `Sources (${sourceCount.toLocaleString()})`;
  }

  const facts = [...sections].reverse().find((section) => section.kind === "data-facts")
    ?.data as TurnFacts | undefined;
  const parts = ["Details"];
  if (facts?.showsStrategy === true && facts.sizeText != null) {
    parts.push(facts.sizeText);
  }
  if (facts?.caveatsText != null) parts.push(facts.caveatsText);
  if (sourceCount > 0) {
    parts.push(`${sourceCount.toLocaleString()} ${countNoun("source", sourceCount)}`);
  }
  return parts.join(" · ");
}

export function TurnSummary(): ReactElement | null {
  const content = useAuiState((s) => s.message.content);
  const [open, setOpen] = useState(false);
  const [furled, setFurled] = useState(true);
  const sections = sectionsOf(content);
  if (sections.length === 0) return null;
  const toggleLabel = labelOf(sections);
  const toggle = () => {
    if (!open) setFurled(false);
    setOpen(!open);
  };
  return (
    <section data-testid="turn-summary" aria-label={toggleLabel} className="mt-2">
      <button
        type="button"
        data-testid="turn-summary-toggle"
        aria-expanded={open}
        onClick={toggle}
        className="inline-flex h-8 w-fit items-center gap-2 rounded-md px-2 text-sm font-medium text-foreground/75 transition-colors hover:bg-muted/50 hover:text-foreground"
      >
        <ChevronRight
          strokeWidth={2.5}
          className={cn(
            "size-4 shrink-0 text-foreground/75 transition-transform",
            open && "rotate-90",
          )}
          aria-hidden
        />
        <span data-testid="turn-summary-label">{toggleLabel}</span>
      </button>
      <div
        className="grid transition-[grid-template-rows] duration-300 ease-[cubic-bezier(0.23,1,0.32,1)]"
        style={{ gridTemplateRows: open ? "1fr" : "0fr" }}
        onTransitionEnd={() => {
          if (!open) setFurled(true);
        }}
      >
        <div
          className="overflow-hidden"
          style={{ visibility: furled && !open ? "hidden" : "visible" }}
        >
          <div
            data-testid="turn-summary-body"
            data-columns="1"
            className="turn-summary-body flex flex-col gap-3 pt-2.5 pb-1"
          >
            {sections.map((section, index) => {
              const Component = summaryComponents[section.kind] as (props: {
                data: unknown;
              }) => ReactElement | null;
              return (
                <div
                  key={`${section.kind}-${String(index)}`}
                  data-testid="summary-section"
                  className="overflow-hidden rounded-md border border-border/60 bg-card p-3"
                >
                  <FigureSectionContext
                    value={{
                      letter: "",
                      title: SECTION_TITLES[section.kind],
                    }}
                  >
                    <Component data={section.data} />
                  </FigureSectionContext>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </section>
  );
}
