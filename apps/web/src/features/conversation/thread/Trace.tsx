"use client";

import { useAuiState } from "@assistant-ui/react";
import type { UIMessage } from "ai";
import { ChevronRight } from "lucide-react";
import { useState, type ReactElement } from "react";
import { buildTrace } from "@veupathdb/assistant-client";
import { toTraceParts } from "@veupathdb/assistant-client/ai-sdk";
import type { WorkLine } from "@strategist/shared";

import { cn } from "@/lib/utils/cn";

import { answeredInALaterMessage } from "../content/parts/cardAnswers";
import { useChatHelpers, type ChatHelpers } from "../runtime/chatHelpersContext";
import type { TraceRowView } from "./traceTypes";
import { turnUsageOf, usageLine, type TraceUsageView } from "./turnUsage";
import { useThreadDevMode } from "./useThreadDevMode";
import { WorkLineRow } from "./WorkLineRow";
import { linesOf, summaryOf, toolsWithTasksRunning, type TurnEnd } from "./workLines";

const LIVE: readonly ChatHelpers["status"][] = ["submitted", "streaming"];

export interface TraceProps {
  lines: readonly WorkLine[];
  calls: ReadonlyMap<string, TraceRowView>;
  end: TurnEnd;
  showRaw: boolean;
  usage: TraceUsageView | null;
}

export function Trace({ lines, calls, end, showRaw, usage }: TraceProps): ReactElement {
  const [open, setOpen] = useState(false);
  return (
    <div data-testid="turn-trace">
      <button
        type="button"
        data-testid="turn-trace-toggle"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className="flex min-h-7 w-full items-center gap-1.5 text-left text-xs text-muted-foreground hover:text-foreground"
      >
        <ChevronRight
          className={cn("size-3 shrink-0 transition-transform", open && "rotate-90")}
          aria-hidden
        />
        <span data-testid="turn-trace-summary" className="truncate">
          {summaryOf(lines)}
        </span>
        {usage !== null && (
          <span
            data-testid="trace-usage"
            title="This turn"
            className="ml-auto shrink-0 font-mono text-[0.6875rem] tabular-nums"
          >
            {usageLine(usage)}
          </span>
        )}
      </button>
      {open && (
        <div className="pl-4">
          {lines.map((line) => (
            <WorkLineRow
              key={line.callIds.join(" ")}
              line={line}
              calls={calls}
              end={end}
              showRaw={showRaw}
            />
          ))}
        </div>
      )}
    </div>
  );
}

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

export function TraceUnderReply(): ReactElement | null {
  const chat = useChatHelpers();
  const dev = useThreadDevMode();
  const messageId = useAuiState((s) => s.message.id);
  const message = chat.messages.find((each) => each.id === messageId);
  if (message === undefined) return null;
  const lines = linesOf(message.parts);
  if (lines.length === 0) return null;
  const end = {
    ended: turnEnded(chat, message),
    answeredLater: answeredInALaterMessage(chat.messages, messageId),
    tasksRunning: toolsWithTasksRunning(chat.messages, message),
  };
  const usage = dev.showUsage ? turnUsageOf(toTraceParts(message.parts)) : null;
  return (
    <Trace
      lines={lines}
      calls={callsOf(message, end)}
      end={end}
      showRaw={dev.showRaw}
      usage={usage}
    />
  );
}
