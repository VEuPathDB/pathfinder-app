"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState, type ReactElement } from "react";
import type { WorkLine } from "@strategist/shared";

import { VennIcon } from "@/features/strategy/graph/components/VennIcon";
import { humanizeToolName } from "@/features/conversation/toolNames";
import { sitesOptions } from "@/lib/api/sites";
import { resolveSite } from "@/lib/sites/currentSite";
import { cn } from "@/lib/utils/cn";
import { useSessionStore } from "@/state/useSessionStore";

import { auditReportLink } from "./auditReportLink";
import { localSearchMatches, otherSiteExperiments } from "./otherSites";
import { RelatedExperiments } from "./RelatedExperiments";
import { formatResearchBadge, parseResearchResults } from "./researchResults";
import { ResearchResultsTable } from "./ResearchResultsTable";
import { TimelineRow } from "./TimelineRow";
import {
  LINE_TONES,
  TIMELINE_TONES,
  WORK_STATUS_GLYPHS,
  WorkCategoryIcon,
} from "./traceGlyphs";
import { TraceRow } from "./TraceRow";
import type { TraceRowView } from "./traceTypes";
import { WorkLineDetails } from "./WorkLineDetails";
import { parseWorkLineDetails } from "./workLineDetailsSchemas";
import {
  callCount,
  formatLookupBadge,
  WorkLineElapsed,
  WorkLineToggle,
  WorkLineWaiting,
} from "./workLineParts";
import { shownStatus, type TurnEnd } from "./workLines";

export interface WorkLineRowProps {
  line: WorkLine;
  calls: ReadonlyMap<string, TraceRowView>;
  end: TurnEnd;
  showRaw: boolean;
  since: number;
  showConnector?: boolean;
}

export function WorkLineRow({
  line,
  calls,
  end,
  showRaw,
  since,
  showConnector = false,
}: WorkLineRowProps): ReactElement {
  const [open, setOpen] = useState(false);
  const [detailsOpenOverride, setDetailsOpenOverride] = useState<boolean | null>(null);
  const { data: sites = [] } = useQuery(sitesOptions());
  const selectedSite = useSessionStore((s) => s.selectedSite);
  const origin = typeof window === "undefined" ? "" : window.location.origin;
  const activeSite = resolveSite(sites, origin, selectedSite);
  const rows = line.callIds.flatMap((id) => calls.get(id) ?? []);
  const toolNames = rows.map((row) => row.toolName);
  const report = rows.map(auditReportLink).find((link) => link !== null) ?? null;
  const localSearches = rows.flatMap((row) =>
    row.toolName === "search_for_searches" ? localSearchMatches(row.output) : [],
  );
  const related = rows.flatMap((row) => otherSiteExperiments(row.output));
  const hasLookupResults = localSearches.length > 0 || related.length > 0;
  const status = shownStatus(line.status, end, toolNames);
  const details = status !== "running" ? parseWorkLineDetails(rows) : null;
  const research = status !== "running" ? parseResearchResults(rows) : null;
  const hasResearch = research !== null;
  const glyph = WORK_STATUS_GLYPHS[status];
  const StatusIcon = glyph.Icon;
  const isInFlight = status === "running" || status === "waiting";
  const tone = LINE_TONES[status];
  const reason = line.reason ?? "";
  const result = line.result ?? "";
  const canToggleLookup = hasLookupResults && status !== "running";
  const canToggleDetails =
    (details !== null || hasLookupResults || hasResearch) && status !== "running";
  const defaultDetailsOpen = details?.kind === "probes";
  const detailsOpen = detailsOpenOverride ?? defaultDetailsOpen;
  const inlineResult =
    status !== "running" &&
    !hasLookupResults &&
    !hasResearch &&
    result !== "" &&
    result.length <= 36 &&
    !result.includes("\n");
  const rawCalls = showRaw && rows.length > 0;
  const probeExplanation =
    details?.kind === "probes" && details.explanation !== null
      ? details.explanation
      : null;

  // Keep the tool's own icon in the timeline circle for every settled status;
  // only in-flight rows show the spinner there.
  const nodeIcon = isInFlight ? (
    <StatusIcon className="size-4 animate-spin" aria-hidden />
  ) : details?.kind === "combine" ? (
    <VennIcon operator={details.combined.operator} width={25} />
  ) : (
    <WorkCategoryIcon toolNames={toolNames} className="size-4" />
  );

  const showStatusBadge = !isInFlight && status !== "ok";
  const statusBadge = showStatusBadge ? (
    <span
      data-testid="work-line-status-badge"
      data-status={status}
      role="img"
      aria-label={glyph.label}
      title={glyph.label}
      className={cn("inline-flex shrink-0 items-center", tone.mark)}
    >
      <StatusIcon className="size-4" aria-hidden />
    </span>
  ) : null;

  const badgeText = canToggleLookup
    ? formatLookupBadge(
        localSearches.length,
        related.length,
        activeSite?.isPortal !== true,
      ) || result
    : research !== null
      ? formatResearchBadge(research)
      : inlineResult
        ? result
        : "";

  const trailingTone =
    status === "ok" || status === "running" || status === "corrected"
      ? "text-muted-foreground"
      : tone.result;

  const trailing =
    badgeText !== "" || statusBadge !== null ? (
      <>
        {statusBadge}
        {badgeText !== "" && (
          <span
            data-testid="work-line-result"
            className={cn("text-xs font-normal tabular-nums", trailingTone)}
          >
            {badgeText}
          </span>
        )}
      </>
    ) : null;

  const actions =
    report !== null || rawCalls ? (
      <>
        {report !== null && (
          <Link
            href={report.href}
            className="text-xs font-medium text-primary underline underline-offset-2 hover:text-primary/80"
          >
            {report.label}
          </Link>
        )}
        {rawCalls && (
          <WorkLineToggle label="Details" open={open} onToggle={() => setOpen(!open)}>
            {callCount(rows.length)}
          </WorkLineToggle>
        )}
      </>
    ) : null;

  const showTuckedResult =
    status !== "running" &&
    !hasLookupResults &&
    !hasResearch &&
    result !== "" &&
    !inlineResult &&
    details === null;

  const subtitle =
    reason !== "" || status === "running" || showTuckedResult ? (
      <>
        {reason !== "" && (
          <p
            data-testid="work-line-reason"
            className="mt-0.5 text-sm leading-relaxed text-foreground/75"
          >
            {reason}
          </p>
        )}
        {status === "running" ? (
          line.waiting == null ? (
            <WorkLineElapsed since={since} />
          ) : (
            <WorkLineWaiting wait={line.waiting} />
          )
        ) : (
          showTuckedResult && (
            <p
              data-testid="work-line-result"
              className={cn("mt-0.5 text-sm", tone.result)}
            >
              {result}
            </p>
          )
        )}
      </>
    ) : null;

  const hasExpandedContent =
    (detailsOpen && (details !== null || hasLookupResults || hasResearch)) ||
    (open && rawCalls);

  const row = (
    <TimelineRow
      testId="work-line"
      tone={TIMELINE_TONES[status]}
      nodeTestId="work-line-status"
      nodeStatus={status}
      icon={nodeIcon}
      title={
        <span data-testid="work-line-words">
          <span data-testid="work-line-text" className={cn("font-medium", tone.text)}>
            {line.action}
          </span>
        </span>
      }
      trailing={trailing}
      actions={actions}
      subtitle={subtitle}
      open={canToggleDetails ? detailsOpen : false}
      onToggle={
        canToggleDetails ? () => setDetailsOpenOverride(!detailsOpen) : undefined
      }
      showConnector={showConnector}
    >
      {hasExpandedContent && (
        <div className="space-y-2.5">
          {detailsOpen && <WorkLineDetails details={details} activeSite={activeSite} />}
          {detailsOpen && hasLookupResults && (
            <RelatedExperiments localSearches={localSearches} experiments={related} />
          )}
          {detailsOpen && hasResearch && <ResearchResultsTable results={research} />}
          {open && rawCalls && (
            <div>
              {rows.map((item) => (
                <TraceRow key={item.key} row={item} nameFor={humanizeToolName} />
              ))}
            </div>
          )}
        </div>
      )}
    </TimelineRow>
  );

  if (probeExplanation === null) return row;

  return (
    <div className="space-y-2">
      <p
        data-testid="probe-explanation"
        className="text-[0.9375rem] leading-7 text-foreground"
      >
        {probeExplanation}
      </p>
      {row}
    </div>
  );
}
