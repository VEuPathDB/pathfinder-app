"use client";

import type { ReactElement } from "react";

import { VennIcon } from "@/features/strategy/graph/components/VennIcon";
import { StatusCheckIcon } from "@/lib/components/StatusCheckIcon";
import { WarningSignIcon } from "@/lib/components/WarningSignIcon";
import { plainCombineVerb } from "@/lib/utils/operatorBadge";

import type { CheckStrategyMismatch, CheckedStep } from "./checkStrategySchema";

function humanizeParamKey(key: string): string {
  const spaced = key.replaceAll("_", " ").trim();
  if (spaced === "") return key;
  return `${spaced.slice(0, 1).toUpperCase()}${spaced.slice(1)}`;
}

function StepCriteria({ step }: { step: CheckedStep }): ReactElement {
  if (step.kind === "combine" && step.operator !== null && step.operator !== "") {
    return (
      <div className="flex flex-wrap items-center gap-1.5 text-foreground/80">
        <VennIcon operator={step.operator} width={20} />
        <span className="font-medium text-foreground">
          {plainCombineVerb(step.operator)}
        </span>
        {step.inputLabels.length > 0 && (
          <span className="text-foreground/75">{step.inputLabels.join(" + ")}</span>
        )}
      </div>
    );
  }
  if (step.kind === "gene_list") {
    return <span className="text-foreground/75">Saved gene set</span>;
  }
  const entries = Object.entries(step.parameters);
  if (entries.length === 0) {
    return <span className="text-muted-foreground">--</span>;
  }
  return (
    <dl className="space-y-0.5 text-foreground/80">
      {entries.map(([key, value]) => (
        <div key={key} className="flex flex-wrap gap-x-1">
          <dt className="font-medium text-foreground/75">{`${humanizeParamKey(key)}:`}</dt>
          <dd className="break-words">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

export function CheckStrategyDetails({
  mismatches,
  steps,
}: {
  mismatches: readonly CheckStrategyMismatch[];
  steps: readonly CheckedStep[];
}): ReactElement {
  return (
    <div
      data-testid="work-line-check-details"
      className="space-y-2 rounded-md border border-border/60 bg-background p-3 text-xs"
    >
      {mismatches.length === 0 ? (
        <p className="flex items-center gap-1.5 font-medium text-success">
          <StatusCheckIcon className="size-3.5 shrink-0" />
          <span>Matches the request</span>
        </p>
      ) : (
        <div className="space-y-1.5">
          {mismatches.map((mismatch, idx) => (
            <p
              key={`${mismatch.kind}-${idx}`}
              className="flex items-start gap-1.5 rounded border border-warning/30 bg-warning/15 px-2.5 py-1.5 text-warning"
            >
              <WarningSignIcon className="mt-0.5 size-3.5 shrink-0" aria-hidden />
              <span>{mismatch.detail}</span>
            </p>
          ))}
        </div>
      )}
      {steps.length > 0 && (
        <div className="overflow-hidden rounded-md border border-border/60">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="bg-muted/40 font-medium text-foreground/75">
                <th scope="col" className="px-3 py-1.5 font-medium">
                  Step
                </th>
                <th scope="col" className="px-3 py-1.5 font-medium">
                  Details
                </th>
                <th scope="col" className="px-3 py-1.5 text-right font-medium">
                  Results
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border/50">
              {steps.map((step, idx) => (
                <tr key={`${step.label}-${idx}`}>
                  <td className="px-3 py-2 align-top">
                    <div className="font-medium text-foreground">{step.label}</div>
                    {step.kind === "search" &&
                      step.searchDisplayName !== null &&
                      step.searchDisplayName !== "" &&
                      step.searchDisplayName !== step.label && (
                        <div className="mt-0.5 text-[0.6875rem] text-muted-foreground">
                          {step.searchDisplayName}
                        </div>
                      )}
                  </td>
                  <td className="px-3 py-2 align-top">
                    <StepCriteria step={step} />
                  </td>
                  <td className="px-3 py-2 text-right align-top font-medium whitespace-nowrap text-foreground tabular-nums">
                    {step.countText !== "" ? step.countText : "--"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
