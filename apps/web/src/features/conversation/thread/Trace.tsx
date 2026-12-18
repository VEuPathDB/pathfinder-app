"use client";

import { useAuiState } from "@assistant-ui/react";
import type { UIMessage } from "ai";
import { Search } from "lucide-react";
import { useState, type ReactElement } from "react";
import { buildTrace } from "@veupathdb/assistant-client";
import { toTraceParts } from "@veupathdb/assistant-client/ai-sdk";
import type { WorkLine, WorkLines } from "@strategist/shared";

import { useProviderPayers } from "@/lib/hooks/useProviderPayers";
import { countNoun } from "@/lib/utils/countNoun";

import { answeredInALaterMessage } from "../content/parts/cardAnswers";
import { currentSeconds } from "../content/statusClock";
import {
  CollapsibleTraceItem,
  useTurnActivityCollapsed,
} from "../content/turnActivityContext";
import { useChatHelpers, type ChatHelpers } from "../runtime/chatHelpersContext";
import { resolveCrossPartLookupRun, splitWorkLinesWithLookups } from "./lookupGroups";
import { TimelineRow } from "./TimelineRow";
import type { TraceRowView } from "./traceTypes";
import { turnUsageOf, usageLine } from "./turnUsage";
import { useThreadDevMode } from "./useThreadDevMode";
import { WorkLineRow } from "./WorkLineRow";
import { linesOf, toolsWithTasksRunning, type TurnEnd } from "./workLines";

const LIVE: readonly ChatHelpers["status"][] = ["submitted", "streaming"];

function turnEnded(chat: ChatHelpers, message: UIMessage): boolean {
  if (!LIVE.includes(chat.status)) return true;
  return chat.messages.at(-1) !== message;
}

function settledRow(row: TraceRowView, end: TurnEnd): TraceRowView {
  return end.answeredLater && row.status === "awaiting-approval"
    ? { ...row, status: "stopped" }
    : row;
}

function callsOf(message: UIMessage, end: TurnEnd): Map<string, TraceRowView> {
  const runs = buildTrace(toTraceParts(message.parts), { turnEnded: end.ended });
  const rows = runs.flatMap((run) => run.groups.flatMap((group) => group.rows));
  return new Map(rows.map((row) => [row.toolCallId, settledRow(row, end)]));
}

function useTurnMessage(): UIMessage | undefined {
  const chat = useChatHelpers();
  const messageId = useAuiState((s) => s.message.id);
  return chat.messages.find((each) => each.id === messageId);
}

function CatalogLookupCluster({
  lines,
  calls,
  end,
  showRaw,
  since,
  showConnector,
}: {
  lines: readonly WorkLine[];
  calls: ReadonlyMap<string, TraceRowView>;
  end: TurnEnd;
  showRaw: boolean;
  since: number;
  showConnector: boolean;
}): ReactElement {
  const [open, setOpen] = useState(false);
  return (
    <TimelineRow
      testId="catalog-lookup-cluster"
      tone="neutral"
      icon={<Search aria-hidden className="size-4" />}
      title="Explored available searches"
      trailing={
        <span className="rounded-full bg-muted px-2 py-0.5 text-xs font-medium text-foreground/80 tabular-nums">
          {`${lines.length} ${countNoun("lookup", lines.length)}`}
        </span>
      }
      open={open}
      onToggle={() => setOpen(!open)}
      showConnector={showConnector}
    >
      {open && (
        <div className="space-y-0">
          {lines.map((line, idx) => (
            <WorkLineRow
              key={line.callIds.join(" ")}
              line={line}
              calls={calls}
              end={end}
              showRaw={showRaw}
              since={since}
              showConnector={idx < lines.length - 1}
            />
          ))}
        </div>
      )}
    </TimelineRow>
  );
}

export function WorkGroup({ data }: { data: WorkLines }): ReactElement | null {
  const chat = useChatHelpers();
  const dev = useThreadDevMode();
  const message = useTurnMessage();
  const collapsed = useTurnActivityCollapsed();
  const [since] = useState(currentSeconds);
  const lines = linesOf(data);
  if (message === undefined || lines.length === 0) return null;
  const end = {
    ended: turnEnded(chat, message),
    answeredLater: answeredInALaterMessage(chat.messages, message.id),
    tasksRunning: toolsWithTasksRunning(chat.messages, message),
  };
  const calls = callsOf(message, end);
  const crossRun = resolveCrossPartLookupRun(message.parts, lines, calls, end, {
    showRaw: dev.showRaw,
  });
  if (crossRun.mode === "skip") return null;

  const segments =
    crossRun.mode === "cluster"
      ? [{ kind: "cluster" as const, lines: crossRun.lines }]
      : splitWorkLinesWithLookups(lines, calls, end, { showRaw: dev.showRaw });

  return (
    <CollapsibleTraceItem collapsed={collapsed}>
      <div data-testid="work-group" className="space-y-0">
        {segments.map((segment, idx) =>
          segment.kind === "cluster" ? (
            <CatalogLookupCluster
              key={`cluster-${segment.lines.map((l) => l.callIds.join("-")).join("_")}`}
              lines={segment.lines}
              calls={calls}
              end={end}
              showRaw={dev.showRaw}
              since={since}
              showConnector={idx < segments.length - 1}
            />
          ) : (
            <WorkLineRow
              key={segment.line.callIds.join(" ")}
              line={segment.line}
              calls={calls}
              end={end}
              showRaw={dev.showRaw}
              since={since}
              showConnector={idx < segments.length - 1}
            />
          ),
        )}
      </div>
    </CollapsibleTraceItem>
  );
}

export function TurnUsageLine(): ReactElement | null {
  const dev = useThreadDevMode();
  const message = useTurnMessage();
  const { payers } = useProviderPayers();
  if (!dev.showUsage || message === undefined) return null;
  const usage = turnUsageOf(toTraceParts(message.parts));
  if (usage === null) return null;
  const ownKey = payers?.[usage.provider] === "user";
  return (
    <p
      data-testid="trace-usage"
      title="This turn"
      className="mt-2 font-mono text-xs text-foreground/75 tabular-nums"
    >
      {usageLine(usage, ownKey)}
    </p>
  );
}
