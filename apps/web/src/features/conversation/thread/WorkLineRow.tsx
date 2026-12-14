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
import { localSearchMatches, otherSiteExperiments } from "./otherSites";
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
    <p data-testid={testId} className={cn("mt-0.5 pl-6 text-[13px]", className)}>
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
  const [lookupOpen, setLookupOpen] = useState(false);
  const rows = line.callIds.flatMap((id) => calls.get(id) ?? []);
  const toolNames = rows.map((row) => row.toolName);
  const report = rows.map(auditReportLink).find((link) => link !== null) ?? null;
  const localSearches = rows.flatMap((row) =>
    row.toolName === "search_for_searches" ? localSearchMatches(row.output) : [],
  );
  const related = rows.flatMap((row) => otherSiteExperiments(row.output));
  const hasLookupResults = localSearches.length > 0 || related.length > 0;
  const status = shownStatus(line.status, end, toolNames);
  const glyph = WORK_STATUS_GLYPHS[status];
  const StatusIcon = glyph.Icon;
  const isInFlight = status === "running" || status === "waiting";
  const hasAttention = !isInFlight && status !== "ok";
  const tone = LINE_TONES[status];
  const reason = line.reason ?? "";
  const result = line.result ?? "";
  const inlineResult =
    status !== "running" &&
    !hasLookupResults &&
    result !== "" &&
    result.length <= 36 &&
    !result.includes("\n");
  const rawCalls = showRaw && rows.length > 0;
  return (
    <div data-testid="work-line" className="py-1.5 text-sm">
      <div
        className={cn("flex min-h-6 items-start", hasAttention ? "gap-1.5" : "gap-2")}
      >
        <span
          data-testid="work-line-status"
          data-status={status}
          className={cn(
            "mt-0.5 inline-flex shrink-0 items-center",
            hasAttention ? "gap-1" : "size-4 justify-center",
            glyph.className,
          )}
        >
          {isInFlight ? (
            <StatusIcon className="size-3.5" aria-hidden />
          ) : (
            <WorkCategoryIcon
              toolNames={toolNames}
              className="size-3.5 shrink-0 text-foreground/65"
            />
          )}
          {hasAttention && (
            <span
              role="img"
              aria-label={glyph.label}
              title={glyph.label}
              className="inline-flex items-center"
            >
              <StatusIcon className="size-3.5 shrink-0" aria-hidden />
            </span>
          )}
        </span>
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
                "rounded-md px-2 py-0.5 text-xs font-medium tabular-nums",
                tone.pill,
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
          className="mt-0.5 pl-6 text-[13px] text-foreground/75"
        >
          {reason}
        </p>
      )}
      {status === "running" ? (
        <Running since={since} wait={line.waiting ?? null} />
      ) : hasLookupResults ? (
        <div className="mt-0.5 pl-6">
          <button
            type="button"
            aria-expanded={lookupOpen}
            aria-label="Search results"
            onClick={() => setLookupOpen(!lookupOpen)}
            className="inline-flex items-center gap-1 rounded py-0.5 text-left text-[13px] text-foreground/80 transition-colors hover:text-foreground"
          >
            <span data-testid="work-line-result" className={tone.result}>
              {result !== "" ? result : "View search results"}
            </span>
            <ChevronRight
              aria-hidden
              className={cn(
                "size-3.5 shrink-0 text-foreground/60 transition-transform",
                lookupOpen && "rotate-90",
              )}
            />
          </button>
        </div>
      ) : (
        result !== "" &&
        !inlineResult && (
          <Tucked testId="work-line-result" className={tone.result}>
            {result}
          </Tucked>
        )
      )}
      {status !== "running" && <WorkLineDetails rows={rows} />}
      {lookupOpen && hasLookupResults && (
        <RelatedExperiments localSearches={localSearches} experiments={related} />
      )}
      {open && rawCalls && (
        <div className="pl-6">
          {rows.map((row) => (
            <TraceRow key={row.key} row={row} nameFor={humanizeToolName} />
          ))}
        </div>
      )}
    </div>
  );
}
