"use client";

import {
  useAui,
  useAuiState,
  type ReasoningMessagePartComponent,
} from "@assistant-ui/react";
import { useState, type ReactElement } from "react";
import { z } from "zod";

import { MessageResponse } from "@/components/ai-elements/message";
import { textOnlyRemarkPlugins } from "@/lib/markdown/htmlAsText";
import { cn } from "@/lib/utils/cn";

import { currentSeconds, formatElapsed, useNowSeconds } from "./statusClock";
import { useChatHelpers } from "../runtime/chatHelpersContext";
import { thoughtHeading } from "./thoughtHeading";
import { drawsNothing, thoughtRun } from "./thoughtRun";

const LINE = "flex min-h-6 items-baseline gap-2 text-sm text-muted-foreground";

function Mark({ moving }: { moving: boolean }): ReactElement {
  return (
    <span
      data-testid="thinking-mark"
      aria-hidden
      className={cn("w-3 shrink-0 text-xs", moving && "animate-pulse")}
    >
      ✻
    </span>
  );
}

export function Thinking({ since }: { since: number }): ReactElement {
  const now = useNowSeconds();
  return (
    <div data-testid="thinking-line" className={LINE}>
      <Mark moving />
      <span>Thinking...</span>
      <span className="text-xs tabular-nums">{formatElapsed(now - since)}</span>
    </div>
  );
}

export function Thought({ texts }: { texts: readonly string[] }): ReactElement {
  const [open, setOpen] = useState(false);
  const { title, body } = thoughtHeading(texts);
  return (
    <div data-testid="thought">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className={cn(LINE, "w-full text-left hover:text-foreground")}
      >
        <Mark moving={false} />
        <span>{title ?? "Thought"}</span>
      </button>
      {open && body !== "" && (
        <div data-testid="thinking-body" className="pl-5 text-xs text-muted-foreground">
          <MessageResponse remarkPlugins={textOnlyRemarkPlugins}>
            {body}
          </MessageResponse>
        </div>
      )}
    </div>
  );
}

const PART_AT = z.object({ type: z.literal("index"), index: z.number() });

function useThoughtRun(): string[] | null {
  const aui = useAui();
  const chat = useChatHelpers();
  const { index } = PART_AT.parse(aui.part.query);
  const parts = useAuiState((s) => s.message.content);
  const live = useAuiState((s) => s.message.status?.type === "running");
  return thoughtRun(parts, index, live ? parts.length - 1 : -1, (part) =>
    drawsNothing(part, chat.messages),
  );
}

export const ThinkingLine: ReasoningMessagePartComponent = ({ status }) => {
  const [since] = useState(currentSeconds);
  const run = useThoughtRun();
  if (status.type === "running") return <Thinking since={since} />;
  return run === null ? null : <Thought texts={run} />;
};
