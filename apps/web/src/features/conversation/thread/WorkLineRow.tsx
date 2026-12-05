"use client";

import { ChevronRight } from "lucide-react";
import Link from "next/link";
import { useState, type ReactElement, type ReactNode } from "react";
import type { WorkLine } from "@strategist/shared";

import { cn } from "@/lib/utils/cn";
import { humanizeToolName } from "@/features/conversation/toolNames";

import { formatElapsed, useNowSeconds } from "../content/statusClock";
import { auditReportLink } from "./auditReportLink";
import { otherSiteExperiments } from "./otherSites";
import { RelatedExperiments } from "./RelatedExperiments";
import { LINE_TONES } from "./traceGlyphs";
import { TraceRow } from "./TraceRow";
import type { TraceRowView } from "./traceTypes";
import { lineText, shownStatus, type TurnEnd } from "./workLines";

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

function Elapsed({ since }: { since: number }): ReactElement {
  const now = useNowSeconds();
  return (
    <span
      data-testid="work-line-elapsed"
      className="shrink-0 text-xs tabular-nums text-muted-foreground"
    >
      {formatElapsed(now - since)}
    </span>
  );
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
  const [callsOpen, setCallsOpen] = useState(false);
  const [relatedOpen, setRelatedOpen] = useState(false);
  const rows = line.callIds.flatMap((id) => calls.get(id) ?? []);
  const report = rows.map(auditReportLink).find((link) => link !== null) ?? null;
  const related = rows.flatMap((row) => otherSiteExperiments(row.output));
  const status = shownStatus(
    line.status,
    end,
    rows.map((row) => row.toolName),
  );
  const tone = LINE_TONES[status];
  const lookups = line.lookups ?? "";
  return (
    <div data-testid="work-line" className="py-0.5 text-sm">
      <div className="flex min-h-6 items-baseline gap-2">
        <span
          data-testid="work-line-status"
          data-status={status}
          aria-hidden
          className={cn("w-3 shrink-0 text-xs", tone.mark)}
        >
          ●
        </span>
        <span data-testid="work-line-text" className={cn("min-w-0", tone.text)}>
          {lineText(line)}
        </span>
        {status === "running" && <Elapsed since={since} />}
        <span className="ml-auto flex shrink-0 items-center gap-2">
          {report !== null && (
            <Link
              href={report.href}
              className="text-xs text-muted-foreground underline underline-offset-2 hover:text-foreground"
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
          {showRaw && rows.length > 0 && (
            <Toggle
              label="Tool calls"
              open={callsOpen}
              onToggle={() => setCallsOpen(!callsOpen)}
            >
              {callCount(rows.length)}
            </Toggle>
          )}
        </span>
      </div>
      {lookups !== "" && (
        <p
          data-testid="work-line-result"
          className="pl-5 text-xs text-muted-foreground"
        >
          <span aria-hidden>⎿</span> {lookups}
        </p>
      )}
      {relatedOpen && <RelatedExperiments experiments={related} />}
      {showRaw && callsOpen && (
        <div className="pl-5">
          {rows.map((row) => (
            <TraceRow key={row.key} row={row} nameFor={humanizeToolName} />
          ))}
        </div>
      )}
    </div>
  );
}
