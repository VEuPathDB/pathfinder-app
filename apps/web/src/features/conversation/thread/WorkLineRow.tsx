"use client";

import { ChevronRight } from "lucide-react";
import Link from "next/link";
import { useState, type ReactElement, type ReactNode } from "react";
import type { WorkLine } from "@strategist/shared";

import { Shimmer } from "@/components/ai-elements/shimmer";
import { cn } from "@/lib/utils/cn";
import { humanizeToolName } from "@/features/conversation/toolNames";

import { formatElapsed, useNowSeconds } from "../content/statusClock";
import { auditReportLink } from "./auditReportLink";
import { otherSiteExperiments } from "./otherSites";
import { RelatedExperiments } from "./RelatedExperiments";
import { LINE_TONES, WORK_STATUS_GLYPHS, WorkCategoryIcon } from "./traceGlyphs";
import { TraceRow } from "./TraceRow";
import type { TraceRowView } from "./traceTypes";
import { WorkLineDetails } from "./WorkLineDetails";
import { shownStatus, type TurnEnd } from "./workLines";

export interface WorkLineRowProps {
  line: WorkLine;
  calls: ReadonlyMap<string, TraceRowView>;
  end: TurnEnd;
  showRaw: boolean;
  since: number;
}

function Toggle({
  label,
  open,
  onToggle,
  children,
}: {
  label: string;
  open: boolean;
  onToggle: () => void;
  children?: ReactNode;
}): ReactElement {
  return (
    <button
      type="button"
      onClick={onToggle}
      aria-expanded={open}
      aria-label={label}
      className="flex shrink-0 items-center gap-0.5 text-xs text-muted-foreground hover:text-foreground"
    >
      <ChevronRight
        className={cn("size-3 transition-transform", open && "rotate-90")}
      />
      {children}
    </button>
  );
}

function Tucked({
  testId,
  className,
  children,
}: {
  testId: string;
  className: string;
  children: ReactNode;
}): ReactElement {
  return (
    <p
      data-testid={testId}
      className={cn("ml-1 border-l border-border/70 pl-3 text-xs", className)}
    >
      {children}
    </p>
  );
}

function Elapsed({ since }: { since: number }): ReactElement {
  const now = useNowSeconds();
  return (
    <Tucked testId="work-line-elapsed" className="tabular-nums text-muted-foreground">
      {formatElapsed(now - since)}
    </Tucked>
  );
}

function Waiting({ wait }: { wait: string }): ReactElement {
  return (
    <Tucked testId="work-line-waiting" className="text-muted-foreground">
      <Shimmer as="span" duration={1.2}>
        {wait}
      </Shimmer>
    </Tucked>
  );
}

function Running({
  since,
  wait,
}: {
  since: number;
  wait: string | null;
}): ReactElement {
  return wait === null ? <Elapsed since={since} /> : <Waiting wait={wait} />;
}

function callCount(count: number): string {
  return count === 1 ? "1 call" : `${String(count)} calls`;
}

export function WorkLineRow({
  line,
  calls,
  end,
  showRaw,
  since,
}: WorkLineRowProps): ReactElement {
  const [open, setOpen] = useState(false);
  const [relatedOpen, setRelatedOpen] = useState(false);
  const rows = line.callIds.flatMap((id) => calls.get(id) ?? []);
  const report = rows.map(auditReportLink).find((link) => link !== null) ?? null;
  const related = rows.flatMap((row) => otherSiteExperiments(row.output));
  const status = shownStatus(
    line.status,
    end,
    rows.map((row) => row.toolName),
  );
  const glyph = WORK_STATUS_GLYPHS[status];
  const StatusIcon = glyph.Icon;
  const toolNames = rows.map((row) => row.toolName);
  const tone = LINE_TONES[status];
  const reason = line.reason ?? "";
  const result = line.result ?? "";
  const inlineResult =
    status !== "running" &&
    result !== "" &&
    result.length <= 36 &&
    !result.includes("\n");
  const rawCalls = showRaw && rows.length > 0;
  return (
    <div data-testid="work-line" className="py-1 text-sm">
      <div className="flex min-h-6 items-start gap-2">
        <span
          data-testid="work-line-status"
          data-status={status}
          aria-hidden
          className={cn(
            "mt-0.5 inline-flex size-4 shrink-0 items-center justify-center",
            glyph.className,
          )}
        >
          <StatusIcon className="size-3.5" />
        </span>
        <WorkCategoryIcon
          toolNames={toolNames}
          className="mt-1 size-3.5 shrink-0 text-foreground/60"
        />
        <span data-testid="work-line-words" className="min-w-0 flex-1">
          <span data-testid="work-line-text" className={cn("font-medium", tone.text)}>
            {line.action}
          </span>
        </span>
        <span className="ml-auto flex shrink-0 items-center gap-2">
          {inlineResult && (
            <span
              data-testid="work-line-result"
              className={cn(
                "rounded-md bg-muted px-2 py-0.5 text-xs font-medium tabular-nums",
                tone.result,
              )}
            >
              {result}
            </span>
          )}
          {report !== null && (
            <Link
              href={report.href}
              className="text-xs font-medium text-primary underline underline-offset-2 hover:text-primary/80"
            >
              {report.label}
            </Link>
          )}
          {related.length > 0 && (
            <Toggle
              label="Related experiments"
              open={relatedOpen}
              onToggle={() => setRelatedOpen(!relatedOpen)}
            />
          )}
          {rawCalls && (
            <Toggle label="Details" open={open} onToggle={() => setOpen(!open)}>
              {callCount(rows.length)}
            </Toggle>
          )}
        </span>
      </div>
      {reason !== "" && (
        <p
          data-testid="work-line-reason"
          className="mt-0.5 pl-6 text-xs text-foreground/75"
        >
          {reason}
        </p>
      )}
      {status === "running" ? (
        <Running since={since} wait={line.waiting ?? null} />
      ) : (
        result !== "" &&
        !inlineResult && (
          <Tucked testId="work-line-result" className={tone.result}>
            {result}
          </Tucked>
        )
      )}
      {status !== "running" && <WorkLineDetails rows={rows} />}
      {relatedOpen && <RelatedExperiments experiments={related} />}
      {open && rawCalls && (
        <div className="pl-5">
          {rows.map((row) => (
            <TraceRow key={row.key} row={row} nameFor={humanizeToolName} />
          ))}
        </div>
      )}
    </div>
  );
}
