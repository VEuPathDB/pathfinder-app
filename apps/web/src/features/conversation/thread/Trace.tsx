"use client";

import { useAuiState } from "@assistant-ui/react";
import type { UIMessage } from "ai";
import { ChevronRight, Search } from "lucide-react";
import { useState, type ReactElement } from "react";
import { buildTrace } from "@veupathdb/assistant-client";
import { toTraceParts } from "@veupathdb/assistant-client/ai-sdk";
import type { WorkLine, WorkLines } from "@strategist/shared";

import { cn } from "@/lib/utils/cn";
import { countNoun } from "@/lib/utils/countNoun";

import { answeredInALaterMessage } from "../content/parts/cardAnswers";
import { currentSeconds } from "../content/statusClock";
import {
  CollapsibleTraceItem,
  useTurnActivityCollapsed,
} from "../content/turnActivityContext";
import { useChatHelpers, type ChatHelpers } from "../runtime/chatHelpersContext";
import { resolveCrossPartLookupRun, splitWorkLinesWithLookups } from "./lookupGroups";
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
}: {
  lines: readonly WorkLine[];
  calls: ReadonlyMap<string, TraceRowView>;
  end: TurnEnd;
  showRaw: boolean;
  since: number;
}): ReactElement {
  const [open, setOpen] = useState(false);
  return (
    <div
      data-testid="catalog-lookup-cluster"
      className="rounded-lg border border-border/60 bg-muted/20 text-sm"
    >
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-sm font-semibold text-foreground transition-colors hover:bg-muted/35"
      >
        <span className="flex min-w-0 items-center gap-2">
          <Search aria-hidden className="size-4 shrink-0 text-foreground/65" />
          <span className="truncate">Explored available searches</span>
          <span className="shrink-0 text-xs font-normal text-foreground/70">
            {`${lines.length} ${countNoun("lookup", lines.length)}`}
          </span>
        </span>
        <ChevronRight
          aria-hidden
          className={cn(
            "size-4 shrink-0 text-foreground/60 transition-transform",
            open && "rotate-90",
          )}
        />
      </button>
      {open && (
        <div className="mx-1.5 mb-1.5 space-y-1 rounded-md bg-background/60 px-2.5 py-1">
          {lines.map((line) => (
            <WorkLineRow
              key={line.callIds.join(" ")}
              line={line}
              calls={calls}
              end={end}
              showRaw={showRaw}
              since={since}
            />
          ))}
        </div>
      )}
    </div>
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
      <div data-testid="work-group" className="space-y-1">
        {segments.map((segment) =>
          segment.kind === "cluster" ? (
            <CatalogLookupCluster
              key={`cluster-${segment.lines.map((l) => l.callIds.join("-")).join("_")}`}
              lines={segment.lines}
              calls={calls}
              end={end}
              showRaw={dev.showRaw}
              since={since}
            />
          ) : (
            <WorkLineRow
              key={segment.line.callIds.join(" ")}
              line={segment.line}
              calls={calls}
              end={end}
              showRaw={dev.showRaw}
              since={since}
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
  if (!dev.showUsage || message === undefined) return null;
  const usage = turnUsageOf(toTraceParts(message.parts));
  if (usage === null) return null;
  return (
    <p
      data-testid="trace-usage"
      title="This turn"
      className="mt-2 font-mono text-xs tabular-nums text-foreground/75"
    >
      {usageLine(usage)}
    </p>
  );
}
