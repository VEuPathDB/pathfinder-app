"use client";

import { AlertTriangle, CircleSlash, X } from "lucide-react";
import type { ReactElement } from "react";

import { cn } from "@/lib/utils/cn";

import type {
  CombineResult,
  FunnelStep,
  ParsedWorkLineDetails,
  ProbeEntry,
} from "./workLineDetailsSchemas";

function formatProbeCount(total: number | null | undefined, cap?: boolean): string {
  if (typeof total !== "number") return "--";
  const base = total.toLocaleString();
  return cap === true ? `${base}+ genes` : `${base} genes`;
}

function formatStepChange(step: FunnelStep): string {
  if (typeof step.keptPercent === "number")
    return `${step.keptPercent.toFixed(1)}% kept`;
  if (typeof step.addedCount === "number")
    return `+${step.addedCount.toLocaleString()}`;
  return "--";
}

function ProbeCountPill({ entry }: { entry: ProbeEntry }): ReactElement {
  if (entry.error != null && entry.error !== "") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-destructive/15 px-2 py-0.5 text-xs font-medium text-destructive tabular-nums">
        <X className="size-3 shrink-0" aria-hidden />
        <span>Error</span>
      </span>
    );
  }
  const isEmpty = entry.totalCount === 0;
  const hasFlags = entry.flags.length > 0;
  const toneClass =
    isEmpty || hasFlags ? "bg-warning/15 text-warning" : "bg-muted text-foreground";
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium tabular-nums",
        toneClass,
      )}
    >
      {isEmpty ? (
        <CircleSlash className="size-3 shrink-0" aria-hidden />
      ) : hasFlags ? (
        <AlertTriangle className="size-3 shrink-0" aria-hidden />
      ) : null}
      <span>{formatProbeCount(entry.totalCount, entry.readToCap)}</span>
    </span>
  );
}

function AnchorSummary({
  held,
  notHeld,
}: {
  held: readonly string[];
  notHeld: readonly string[];
}): ReactElement | null {
  if (held.length === 0 && notHeld.length === 0) return null;
  return (
    <div className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-xs">
      {held.length > 0 && (
        <span className="text-success">{`Includes anchors: ${held.join(", ")}`}</span>
      )}
      {notHeld.length > 0 && (
        <span className="text-warning">{`Dropped anchors: ${notHeld.join(", ")}`}</span>
      )}
    </div>
  );
}

function ProbeTable({ probes }: { probes: readonly ProbeEntry[] }): ReactElement {
  return (
    <div
      data-testid="work-line-probe-details"
      className="overflow-hidden rounded-md border border-border/60 bg-background"
    >
      <table className="w-full border-collapse text-left text-[13px]">
        <thead>
          <tr className="bg-muted/40 text-xs font-medium text-foreground/75">
            <th scope="col" className="px-3 py-1.5 font-medium">
              Search
            </th>
            <th scope="col" className="px-3 py-1.5 text-right font-medium">
              Result
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border/50">
          {probes.map((probe, idx) => {
            const displayName =
              probe.searchDisplayName != null && probe.searchDisplayName !== ""
                ? probe.searchDisplayName
                : probe.label;
            const distinctGoal =
              probe.searchDisplayName != null &&
              probe.searchDisplayName !== "" &&
              probe.searchDisplayName !== probe.label;
            const flags = probe.flags;
            return (
              <tr key={`${probe.label}-${idx}`}>
                <td className="px-3 py-2 align-top">
                  <div>
                    <span className="font-medium text-foreground">{displayName}</span>
                    {distinctGoal && (
                      <span className="ml-1.5 text-foreground/75">
                        {`(${probe.label})`}
                      </span>
                    )}
                  </div>
                  {probe.parameterSummary != null && probe.parameterSummary !== "" && (
                    <p className="mt-0.5 text-xs text-foreground/75">
                      {probe.parameterSummary}
                    </p>
                  )}
                  {probe.error != null && probe.error !== "" && (
                    <p className="mt-1 flex items-start gap-1.5 text-xs text-destructive">
                      <X className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                      <span>{probe.error}</span>
                    </p>
                  )}
                  {flags.map((flag, fIdx) => (
                    <p
                      key={`${flag.kind}-${fIdx}`}
                      className={cn(
                        "mt-1 flex items-start gap-1.5 text-xs",
                        flag.severity === "error" ? "text-destructive" : "text-warning",
                      )}
                    >
                      <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                      <span>{flag.message}</span>
                    </p>
                  ))}
                  <AnchorSummary
                    held={probe.heldAnchors}
                    notHeld={probe.notHeldAnchors}
                  />
                </td>
                <td className="px-3 py-2 text-right align-top whitespace-nowrap">
                  <ProbeCountPill entry={probe} />
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function CombineTable({ combined }: { combined: CombineResult }): ReactElement {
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
      {funnel.length > 0 && (
        <table className="w-full border-collapse text-left text-[13px]">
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
                "flex items-start gap-1.5 text-xs",
                flag.severity === "error" ? "text-destructive" : "text-warning",
              )}
            >
              <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden />
              <span>{flag.message}</span>
            </p>
          ))}
          <AnchorSummary held={held} notHeld={notHeld} />
        </div>
      )}
    </div>
  );
}

export function WorkLineDetails({
  details,
}: {
  details: ParsedWorkLineDetails | null;
}): ReactElement | null {
  if (details === null) return null;
  if (details.kind === "probes") return <ProbeTable probes={details.probes} />;
  return <CombineTable combined={details.combined} />;
}
