"use client";

import { useAuiState } from "@assistant-ui/react";
import { ChevronRight } from "lucide-react";
import { useState, type ReactElement } from "react";
import type { ResearchSourcesPayload, TurnFacts } from "@strategist/shared";

import { cn } from "@/lib/utils/cn";

import {
  FULL_WIDTH,
  LATEST_ONLY,
  SECTION_TITLES,
  SUMMARY_KINDS,
  isSummaryKind,
  summaryComponents,
  type SummaryKind,
} from "../content/summaryParts";
import { factsBesideAChange, factsShowAnything } from "../content/parts/DataFacts";
import { hasStrategyChange } from "../content/parts/StrategyChangeLine";
import { protocolPart, type StructuralPart } from "../parts";
import { FigureSectionContext } from "./figureSection";

const TWO_COLUMNS_FROM = 3;
const LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";

interface Section {
  kind: SummaryKind;
  data: unknown;
}

function draws(kind: SummaryKind, data: unknown): boolean {
  switch (kind) {
    case "data-facts":
      return factsShowAnything(data as TurnFacts);
    case "data-research.sources":
      return ((data as ResearchSourcesPayload).sources ?? []).length > 0;
    case "data-eda.analysis-state":
      return true;
  }
}

function sectionsOf(content: readonly StructuralPart[]): Section[] {
  const found = new Map<SummaryKind, unknown[]>();
  const changed = hasStrategyChange(content);
  for (const part of content) {
    const { type, data: sent } = protocolPart(part);
    const data =
      changed && type === "data-facts" ? factsBesideAChange(sent as TurnFacts) : sent;
    if (!isSummaryKind(type) || !draws(type, data)) continue;
    found.set(type, [...(found.get(type) ?? []), data]);
  }
  return SUMMARY_KINDS.flatMap((kind) => {
    const all = found.get(kind) ?? [];
    return (LATEST_ONLY.has(kind) ? all.slice(-1) : all).map((data) => ({
      kind,
      data,
    }));
  });
}

function plural(count: number, noun: string): string {
  return `${count.toLocaleString()} ${count === 1 ? noun : `${noun}s`}`;
}

function labelOf(sections: readonly Section[]): string {
  const facts = [...sections].reverse().find((section) => section.kind === "data-facts")
    ?.data as TurnFacts | undefined;
  const parts = ["Summary", plural(sections.length, "section")];
  if (facts?.rootCount != null) {
    parts.push(plural(facts.rootCount, facts.recordNoun ?? "gene"));
  }
  const caveats = (facts?.caveats ?? []).length;
  if (caveats > 0) parts.push(plural(caveats, "caveat"));
  return parts.join(" · ");
}

export function TurnSummary(): ReactElement | null {
  const content = useAuiState((s) => s.message.content);
  const [open, setOpen] = useState(true);
  const [furled, setFurled] = useState(false);
  const sections = sectionsOf(content);
  if (sections.length === 0) return null;
  const columns = sections.length >= TWO_COLUMNS_FROM ? 2 : 1;
  const toggle = () => {
    if (!open) setFurled(false);
    setOpen(!open);
  };
  return (
    <section data-testid="turn-summary" aria-label="Summary" className="mt-2">
      <button
        type="button"
        data-testid="turn-summary-toggle"
        aria-expanded={open}
        onClick={toggle}
        className="flex h-7 w-full items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground"
      >
        <ChevronRight
          className={cn("size-3 shrink-0 transition-transform", open && "rotate-90")}
          aria-hidden
        />
        <span data-testid="turn-summary-label">{labelOf(sections)}</span>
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
            data-columns={String(columns)}
            className={cn(
              "turn-summary-body pt-3 pb-1",
              columns === 2 && "md:columns-2 md:gap-8",
            )}
          >
            {sections.map((section, index) => {
              const Component = summaryComponents[section.kind] as (props: {
                data: unknown;
              }) => ReactElement | null;
              return (
                <div
                  key={`${section.kind}-${String(index)}`}
                  data-testid="summary-section"
                  className={cn(
                    "mb-6 last:mb-0",
                    FULL_WIDTH.has(section.kind) && "[column-span:all]",
                  )}
                >
                  <FigureSectionContext
                    value={{
                      letter: LETTERS[index] ?? String(index + 1),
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
