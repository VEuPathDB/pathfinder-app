"use client";

import type {
  DraftFlag,
  DraftSampleRecord,
  DraftSnapshot,
  DraftStepSummary,
} from "@strategist/shared";
import { AlertCircle, AlertTriangle, ChevronDown } from "lucide-react";
import { useState } from "react";

import { VennIcon } from "@/features/strategy/graph/components/VennIcon";
import { cn } from "@/lib/utils/cn";

import { RailSection } from "./RailSection";

function truncateValue(value: string, maxLength = 32): string {
  return value.length > maxLength ? `${value.slice(0, maxLength - 3)}...` : value;
}

function formatDraftParams(
  parameters: Record<string, string> | undefined,
): string | null {
  if (parameters == null) return null;
  const entries = Object.entries(parameters).filter(([, v]) => v.trim() !== "");
  if (entries.length === 0) return null;
  const shown = entries.slice(0, 3).map(([k, v]) => `${k}: ${truncateValue(v.trim())}`);
  const rest = entries.length - shown.length;
  return rest > 0 ? `${shown.join(" · ")} · +${rest} more` : shown.join(" · ");
}

function formatDraftCount(step: DraftStepSummary): string {
  if (typeof step.totalCount !== "number") return "...";
  const base = step.totalCount.toLocaleString();
  return step.readToCap === true ? `${base}+` : base;
}

function FlagLine({ flag }: { flag: DraftFlag }) {
  const isError = flag.severity === "error";
  return (
    <p
      data-testid={`draft-flag-${flag.kind}`}
      className={cn(
        "flex items-start gap-1.5 text-xs",
        isError ? "text-destructive" : "text-warning",
      )}
    >
      {isError ? (
        <AlertCircle className="mt-0.5 size-3.5 shrink-0" aria-hidden />
      ) : (
        <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden />
      )}
      <span>{flag.message}</span>
    </p>
  );
}

function SampleGenesList({ genes }: { genes: readonly DraftSampleRecord[] }) {
  const [expanded, setExpanded] = useState(false);
  if (genes.length === 0) return null;
  return (
    <div className="pt-0.5">
      <button
        type="button"
        onClick={() => setExpanded((open) => !open)}
        aria-expanded={expanded}
        className="inline-flex items-center gap-1 text-xs text-muted-foreground transition-colors hover:text-foreground"
      >
        <ChevronDown
          aria-hidden
          className={cn("size-3 transition-transform", expanded && "rotate-180")}
        />
        <span>{`Sample genes (${genes.length})`}</span>
      </button>
      {expanded && (
        <ul className="mt-1 flex flex-col gap-1 border-l border-border pl-2">
          {genes.map((gene) => (
            <li key={gene.geneId} className="text-xs text-muted-foreground">
              <span className="font-medium text-foreground">{gene.geneId}</span>
              {gene.geneName != null &&
                gene.geneName !== "" &&
                gene.geneName !== gene.geneId && (
                  <span className="text-foreground">{` (${gene.geneName})`}</span>
                )}
              {gene.product != null && gene.product !== "" && (
                <span>{` - ${gene.product}`}</span>
              )}
              {gene.organism != null && gene.organism !== "" && (
                <span>{` [${gene.organism}]`}</span>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function DraftStepRow({ step, active }: { step: DraftStepSummary; active: boolean }) {
  const paramSummary = formatDraftParams(step.parameters);
  const flags = step.flags ?? [];
  const sampleGenes = step.sampleGenes ?? [];
  return (
    <li
      data-testid={`draft-step-${step.handle}`}
      className={cn(
        "flex flex-col gap-1 rounded-md border px-2.5 py-2",
        active ? "border-primary/40 bg-primary/5" : "border-border bg-card",
      )}
    >
      <div className="flex items-center gap-1.5">
        <span aria-hidden className="flex w-4 shrink-0 items-center justify-start">
          {step.kind === "combine" && step.operator != null ? (
            <VennIcon operator={step.operator} width={16} />
          ) : (
            <span className="inline-block size-2 rounded-full bg-[hsl(var(--kind-leaf))]" />
          )}
        </span>
        <span className="min-w-0 flex-1 truncate text-xs font-medium text-foreground">
          {step.label}
        </span>
        <span className="shrink-0 text-xs tabular-nums text-muted-foreground">
          {formatDraftCount(step)}
          {typeof step.genomePercent === "number" &&
            ` (${step.genomePercent.toFixed(1)}% of genome)`}
        </span>
      </div>
      {paramSummary !== null && (
        <p className="truncate pl-6 text-xs text-muted-foreground" title={paramSummary}>
          {paramSummary}
        </p>
      )}
      {flags.length > 0 && (
        <div className="flex flex-col gap-0.5 pl-6">
          {flags.map((flag, idx) => (
            <FlagLine key={`${flag.kind}-${idx}`} flag={flag} />
          ))}
        </div>
      )}
      {sampleGenes.length > 0 && (
        <div className="pl-6">
          <SampleGenesList genes={sampleGenes} />
        </div>
      )}
    </li>
  );
}

export function DraftStrategySection({
  snapshot,
  isStreaming = false,
}: {
  snapshot: DraftSnapshot;
  isStreaming?: boolean;
}) {
  const steps = snapshot.steps ?? [];
  if (steps.length === 0) return null;
  return (
    <RailSection>
      <div data-testid="draft-strategy-section" className="flex flex-col gap-2.5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <span className="rounded bg-primary/10 px-1.5 py-0.5 text-xs font-medium text-primary">
              Draft
            </span>
            {isStreaming && (
              <span className="rounded bg-muted px-1.5 py-0.5 text-xs text-muted-foreground">
                Checking
              </span>
            )}
          </div>
          <span className="text-xs text-muted-foreground">
            {`${steps.length} ${steps.length === 1 ? "step" : "steps"}`}
          </span>
        </div>
        <ol className="flex flex-col gap-1.5">
          {steps.map((step) => (
            <DraftStepRow
              key={step.handle}
              step={step}
              active={snapshot.activeHandle === step.handle}
            />
          ))}
        </ol>
      </div>
    </RailSection>
  );
}
