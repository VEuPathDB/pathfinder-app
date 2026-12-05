"use client";

import { ChevronRight, CornerDownRight } from "lucide-react";
import Link from "next/link";
import { useState, type ReactElement } from "react";
import type { WorkLine } from "@strategist/shared";

import { cn } from "@/lib/utils/cn";
import { humanizeToolName } from "@/features/conversation/toolNames";

import { auditReportLink } from "./auditReportLink";
import { otherSiteExperiments } from "./otherSites";
import { RelatedExperiments } from "./RelatedExperiments";
import { LINE_GLYPHS } from "./traceGlyphs";
import { TraceRow } from "./TraceRow";
import type { TraceRowView } from "./traceTypes";
import { shownStatus, type TurnEnd } from "./workLines";

export interface WorkLineRowProps {
  line: WorkLine;
  calls: ReadonlyMap<string, TraceRowView>;
  end: TurnEnd;
  showRaw: boolean;
}

function Toggle({
  label,
  open,
  onToggle,
}: {
  label: string;
  open: boolean;
  onToggle: () => void;
}): ReactElement {
  return (
    <button
      type="button"
      onClick={onToggle}
      aria-expanded={open}
      aria-label={label}
      className="shrink-0 text-muted-foreground hover:text-foreground"
    >
      <ChevronRight
        className={cn("size-3 transition-transform", open && "rotate-90")}
      />
    </button>
  );
}

export function WorkLineRow({
  line,
  calls,
  end,
  showRaw,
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
  const glyph = LINE_GLYPHS[status];
  const lookups = line.lookups ?? "";
  const reason = line.reason ?? "";
  const result = line.result ?? "";
  return (
    <div data-testid="work-line" className="py-0.5 text-xs">
      <div className="flex min-h-6 items-center gap-2">
        <glyph.Icon
          data-testid="work-line-status"
          data-status={status}
          className={cn("size-3 shrink-0", glyph.className)}
          aria-hidden
        />
        <span data-testid="work-line-text" className="text-foreground/80">
          {line.action}
        </span>
        {reason !== "" && (
          <span
            data-testid="work-line-reason"
            className="truncate text-muted-foreground"
          >
            {reason}
          </span>
        )}
        <span className="ml-auto flex shrink-0 items-center gap-2">
          {report !== null && (
            <Link
              href={report.href}
              className="text-muted-foreground underline underline-offset-2 hover:text-foreground"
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
            />
          )}
        </span>
      </div>
      {result !== "" && (
        <p className="flex items-center gap-1 pl-5 text-muted-foreground">
          <CornerDownRight className="size-3 shrink-0" aria-hidden />
          <span data-testid="work-line-result">{result}</span>
        </p>
      )}
      {lookups !== "" && (
        <p data-testid="work-line-lookups" className="pl-5 text-muted-foreground">
          {lookups}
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
