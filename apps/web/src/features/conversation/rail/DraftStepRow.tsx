"use client";

import type {
  DraftFlag,
  DraftSampleRecord,
  DraftStepSummary,
} from "@strategist/shared";
import { AlertCircle, AlertTriangle, ChevronDown } from "lucide-react";
import { useState } from "react";

import { VennIcon } from "@/features/strategy/graph/components/VennIcon";
import { cn } from "@/lib/utils/cn";
import { humanizeParamKey } from "@/lib/utils/humanizeParamKey";
import { operatorBadge } from "@/lib/utils/operatorBadge";

export type GeneUrlFn = (geneId: string) => string | undefined;

function truncateValue(value: string, maxLength = 32): string {
  return value.length > maxLength ? `${value.slice(0, maxLength - 3)}...` : value;
}

function formatDraftParams(
  parameters: Record<string, string> | undefined,
): string | null {
  if (parameters == null) return null;
  const entries = Object.entries(parameters).filter(([, v]) => v.trim() !== "");
  if (entries.length === 0) return null;
  const shown = entries
    .slice(0, 2)
    .map(([k, v]) => `${humanizeParamKey(k)}: ${truncateValue(v.trim())}`);
  const rest = entries.length - shown.length;
  return rest > 0 ? `${shown.join(" · ")} · +${rest}` : shown.join(" · ");
}

function formatDraftCount(step: DraftStepSummary): string {
  if (typeof step.totalCount !== "number") return "...";
  const base = step.totalCount.toLocaleString();
  return step.readToCap === true ? `${base}+` : base;
}

function combineDeltaLabel(step: DraftStepSummary): string | null {
  if (typeof step.keptPercent === "number") {
    return `${step.keptPercent.toFixed(1)}% kept`;
  }
  if (typeof step.addedCount === "number") {
    const sign = step.addedCount >= 0 ? "+" : "";
    return `${sign}${step.addedCount.toLocaleString()}`;
  }
  return null;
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

function SampleGenesList({
  genes,
  geneUrl,
}: {
  genes: readonly DraftSampleRecord[];
  geneUrl?: GeneUrlFn;
}) {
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
          {genes.map((gene) => {
            const href = geneUrl?.(gene.geneId);
            return (
              <li key={gene.geneId} className="text-xs text-muted-foreground">
                {href !== undefined ? (
                  <a
                    href={href}
                    target="_blank"
                    rel="noreferrer"
                    className="font-medium text-primary underline-offset-2 hover:underline"
                  >
                    {gene.geneId}
                  </a>
                ) : (
                  <span className="font-medium text-foreground">{gene.geneId}</span>
                )}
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
            );
          })}
        </ul>
      )}
    </div>
  );
}

export function DraftStepRow({
  step,
  active,
  muted = false,
  geneUrl,
}: {
  step: DraftStepSummary;
  active: boolean;
  muted?: boolean;
  geneUrl?: GeneUrlFn;
}) {
  const paramSummary =
    step.parameterSummary != null && step.parameterSummary !== ""
      ? step.parameterSummary
      : formatDraftParams(step.parameters);
  const deltaLabel = combineDeltaLabel(step);
  const genomeLabel =
    typeof step.genomePercent === "number"
      ? `${step.genomePercent.toFixed(1)}% of genome`
      : null;
  const metaParts = [deltaLabel, genomeLabel].filter(
    (part): part is string => part !== null,
  );
  const flags = step.flags ?? [];
  const sampleGenes = step.sampleGenes ?? [];
  return (
    <div
      data-testid={`draft-step-${step.handle}`}
      className={cn(
        "flex flex-col gap-1 rounded-md border px-2 py-1.5 transition-colors",
        active
          ? "border-primary/40 bg-primary/5"
          : muted
            ? "border-transparent opacity-75"
            : "border-transparent hover:bg-muted/40",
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
        {step.kind === "combine" && step.operator != null && (
          <span
            aria-hidden
            className="shrink-0 rounded bg-muted px-1 py-0.5 text-xs font-semibold leading-none text-muted-foreground"
          >
            {operatorBadge(step.operator)}
          </span>
        )}
        <span className="shrink-0 text-xs tabular-nums text-muted-foreground">
          {formatDraftCount(step)}
        </span>
      </div>
      {(metaParts.length > 0 || paramSummary !== null) && (
        <div className="flex flex-col gap-0.5 pl-5.5">
          {metaParts.length > 0 && (
            <p className="text-xs text-muted-foreground">{metaParts.join(" · ")}</p>
          )}
          {paramSummary !== null && (
            <p className="truncate text-xs text-muted-foreground" title={paramSummary}>
              {paramSummary}
            </p>
          )}
        </div>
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
          <SampleGenesList
            genes={sampleGenes}
            {...(geneUrl !== undefined && { geneUrl })}
          />
        </div>
      )}
    </div>
  );
}
