"use client";

import type {
  ExecutionPlan,
  ExecutionPlanStep,
  PlanStepStatus,
} from "@strategist/shared";
import { executionPlanSchema } from "@strategist/shared/generated/zod/executionPlanSchema";
import {
  ChevronDown,
  ChevronRight,
  Circle,
  ListChecks,
  Loader2,
  MinusCircle,
} from "lucide-react";
import { useState, type ReactElement } from "react";

import { StatusCheckIcon } from "@/lib/components/StatusCheckIcon";
import { StatusErrorIcon } from "@/lib/components/StatusErrorIcon";
import { cn } from "@/lib/utils/cn";

import { isCurrentWire } from "../currentWire";
import { StalePartNotice } from "../StalePartNotice";

function StepStatusIcon({ status }: { status: PlanStepStatus }): ReactElement {
  if (status === "done") {
    return <StatusCheckIcon className="mt-0.5 size-4 shrink-0" />;
  }
  if (status === "in_progress") {
    return (
      <Loader2
        className="mt-0.5 size-4 shrink-0 animate-spin text-primary"
        aria-label="In progress"
      />
    );
  }
  if (status === "failed") {
    return (
      <StatusErrorIcon
        className="mt-0.5 size-4 shrink-0"
        aria-hidden={false}
        role="img"
        aria-label="Failed"
      />
    );
  }
  if (status === "skipped") {
    return (
      <MinusCircle
        className="mt-0.5 size-4 shrink-0 text-muted-foreground"
        aria-label="Skipped"
      />
    );
  }
  return (
    <Circle
      className="mt-0.5 size-4 shrink-0 text-muted-foreground"
      aria-label="Pending"
    />
  );
}

function StepRow({ step }: { step: ExecutionPlanStep }): ReactElement {
  const status = step.status ?? "pending";
  const active = status === "in_progress";
  const done = status === "done";
  const skipped = status === "skipped";
  return (
    <li
      data-testid={`plan-step-${step.id}`}
      data-status={status}
      className={cn(
        "flex items-start gap-2.5 rounded-md px-2 py-1.5 text-sm",
        active && "bg-primary/5",
      )}
    >
      <StepStatusIcon status={status} />
      <div className="min-w-0 flex-1">
        <p
          className={cn(
            "leading-snug",
            active && "font-medium text-foreground",
            done && "text-muted-foreground",
            skipped && "text-muted-foreground line-through",
          )}
        >
          {step.title}
        </p>
        {step.note != null && step.note !== "" && (
          <p className="mt-0.5 text-xs text-muted-foreground">{step.note}</p>
        )}
      </div>
    </li>
  );
}

function ExecutionPlanCard({ data }: { data: ExecutionPlan }): ReactElement {
  const [expanded, setExpanded] = useState(true);
  const steps = data.steps ?? [];
  const doneCount = steps.filter(
    (s) => s.status === "done" || s.status === "skipped",
  ).length;
  const allComplete =
    steps.length > 0 &&
    steps.every((s) => s.status === "done" || s.status === "skipped");

  return (
    <div
      data-testid="data-execution-plan"
      className="min-w-0 overflow-hidden rounded-lg border border-border/80 bg-card text-card-foreground"
    >
      <button
        type="button"
        onClick={() => setExpanded((open) => !open)}
        aria-expanded={expanded}
        className="flex w-full items-center justify-between gap-2 bg-muted/30 px-3 py-2 text-left transition-colors hover:bg-muted/50"
      >
        <div className="flex min-w-0 items-center gap-2">
          <ListChecks className="size-4 shrink-0 text-primary" aria-hidden />
          <span className="shrink-0 text-sm font-medium">Plan</span>
          <span className="truncate text-xs text-muted-foreground" title={data.goal}>
            {data.goal}
          </span>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <span className="inline-flex items-center gap-1 rounded-full bg-background/80 px-2 py-0.5 text-xs text-muted-foreground">
            {allComplete && <StatusCheckIcon className="size-3.5 shrink-0" />}
            <span>{`${String(doneCount)} of ${String(steps.length)} steps`}</span>
          </span>
          {expanded ? (
            <ChevronDown className="size-4 text-muted-foreground" aria-hidden />
          ) : (
            <ChevronRight className="size-4 text-muted-foreground" aria-hidden />
          )}
        </div>
      </button>

      {expanded && steps.length > 0 && (
        <ol className="space-y-1 p-2.5">
          {steps.map((step) => (
            <StepRow key={step.id} step={step} />
          ))}
        </ol>
      )}
    </div>
  );
}

export function DataExecutionPlan({ data }: { data: unknown }): ReactElement {
  if (!isCurrentWire(executionPlanSchema, data)) {
    return <StalePartNotice subject="Plan" />;
  }
  return <ExecutionPlanCard data={data} />;
}
