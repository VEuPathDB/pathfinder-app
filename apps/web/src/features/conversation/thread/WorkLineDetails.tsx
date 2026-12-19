"use client";

import type { SiteResponse } from "@strategist/shared";
import { CheckCircle2 } from "lucide-react";
import type { ReactElement } from "react";

import { VennIcon } from "@/features/strategy/graph/components/VennIcon";
import { WarningSignIcon } from "@/lib/components/WarningSignIcon";
import { cn } from "@/lib/utils/cn";
import { plainCombineVerb } from "@/lib/utils/operatorBadge";

import { ProbeDetailsTable } from "./ProbeDetailsTable";
import { AnchorSummary } from "./ReferenceGenes";
import type {
  CheckStrategyMismatch,
  CombineResult,
  FunnelStep,
  ParsedWorkLineDetails,
} from "./workLineDetailsSchemas";

function formatStepChange(step: FunnelStep): string {
  if (typeof step.keptPercent === "number")
    return `${step.keptPercent.toFixed(1)}% kept`;
  if (typeof step.addedCount === "number")
    return `+${step.addedCount.toLocaleString()}`;
  return "--";
}

function CombineTable({
  combined,
  activeSite,
}: {
  combined: CombineResult;
  activeSite?: SiteResponse | null | undefined;
}): ReactElement {
  const funnel = combined.funnel;
  const held = combined.heldAnchors;
  const notHeld = combined.notHeldAnchors;
  const flags = combined.flags;
  const hasFooter = flags.length > 0 || held.length > 0 || notHeld.length > 0;

  return (
    <div
      data-testid="work-line-combine-details"
      className="overflow-hidden rounded-md border border-border/60 bg-background"
    >
      <div className="flex items-center gap-2 bg-muted/40 px-3 py-1.5 text-xs">
        <VennIcon operator={combined.operator} width={24} />
        <span className="font-medium text-foreground/75">
          {plainCombineVerb(combined.operator)}
        </span>
        {combined.label !== "" && (
          <span className="min-w-0 truncate font-medium text-foreground">
            {combined.label}
          </span>
        )}
      </div>
      {funnel.length > 0 && (
        <table className="w-full border-collapse text-left text-sm">
          <thead>
            <tr className="bg-muted/40 text-xs font-medium text-foreground/75">
              <th scope="col" className="px-3 py-1.5 font-medium">
                Step
              </th>
              <th scope="col" className="px-3 py-1.5 text-right font-medium">
                Input
              </th>
              <th scope="col" className="px-3 py-1.5 text-right font-medium">
                Result
              </th>
              <th scope="col" className="px-3 py-1.5 text-right font-medium">
                Change
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border/50">
            {funnel.map((step, idx) => (
              <tr key={`${step.label}-${idx}`}>
                <td className="px-3 py-2 align-top font-medium text-foreground">
                  {step.label}
                </td>
                <td className="px-3 py-2 text-right align-top whitespace-nowrap text-foreground/75 tabular-nums">
                  {step.inputCount.toLocaleString()}
                </td>
                <td className="px-3 py-2 text-right align-top font-medium whitespace-nowrap text-foreground tabular-nums">
                  {`${step.cumulativeCount.toLocaleString()} genes`}
                </td>
                <td className="px-3 py-2 text-right align-top whitespace-nowrap text-foreground/75 tabular-nums">
                  {formatStepChange(step)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {hasFooter && (
        <div className="space-y-1 bg-muted/30 px-3 py-2">
          {flags.map((flag, idx) => (
            <p
              key={`${flag.kind}-${idx}`}
              className={cn(
                "flex items-start gap-1.5 rounded border px-2 py-1 text-xs",
                flag.severity === "error"
                  ? "border-destructive/30 bg-destructive/10 text-destructive"
                  : "border-warning/30 bg-warning/15 text-warning",
              )}
            >
              <WarningSignIcon className="mt-0.5 size-3.5 shrink-0" aria-hidden />
              <span>{flag.message}</span>
            </p>
          ))}
          <AnchorSummary held={held} notHeld={notHeld} activeSite={activeSite} />
        </div>
      )}
    </div>
  );
}

function CheckStrategyDetails({
  mismatches,
  strategy,
}: {
  mismatches: readonly CheckStrategyMismatch[];
  strategy: readonly string[];
}): ReactElement {
  return (
    <div
      data-testid="work-line-check-details"
      className="space-y-2 rounded-md border border-border/60 bg-background p-3 text-xs"
    >
      {mismatches.length === 0 ? (
        <p className="flex items-center gap-1.5 font-medium text-success">
          <CheckCircle2 className="size-3.5 shrink-0" aria-hidden />
          <span>Matches the request</span>
        </p>
      ) : (
        <div className="space-y-1.5">
          {mismatches.map((mismatch, idx) => (
            <p
              key={`${mismatch.kind}-${idx}`}
              className="flex items-start gap-1.5 rounded border border-warning/30 bg-warning/15 px-2 py-1 text-warning"
            >
              <WarningSignIcon className="mt-0.5 size-3.5 shrink-0" aria-hidden />
              <span>{mismatch.detail}</span>
            </p>
          ))}
        </div>
      )}
      {strategy.length > 0 && (
        <ul className="space-y-0.5 rounded bg-muted/25 p-2 text-foreground/80">
          {strategy.map((line, idx) => (
            <li key={`${line}-${idx}`}>{line}</li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function WorkLineDetails({
  details,
  activeSite,
}: {
  details: ParsedWorkLineDetails | null;
  activeSite?: SiteResponse | null | undefined;
}): ReactElement | null {
  if (details === null) return null;
  if (details.kind === "probes") {
    return (
      <ProbeDetailsTable
        probes={details.probes}
        referenceGenes={details.referenceGenes}
        activeSite={activeSite}
      />
    );
  }
  if (details.kind === "check") {
    return (
      <CheckStrategyDetails
        mismatches={details.mismatches}
        strategy={details.strategy}
      />
    );
  }
  return <CombineTable combined={details.combined} activeSite={activeSite} />;
}
