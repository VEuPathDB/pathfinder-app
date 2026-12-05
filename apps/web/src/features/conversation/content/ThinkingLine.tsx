"use client";

import type { ReasoningMessagePartComponent } from "@assistant-ui/react";
import { useState, type ReactElement } from "react";

import { MessageResponse } from "@/components/ai-elements/message";
import { cn } from "@/lib/utils/cn";

import { currentSeconds, formatElapsed, useNowSeconds } from "./statusClock";
import { thinkingTitle } from "./thinkingTitle";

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

function Thinking({ since }: { since: number }): ReactElement {
  const now = useNowSeconds();
  return (
    <div data-testid="thinking-line" className={LINE}>
      <Mark moving />
      <span>Thinking...</span>
      <span className="text-xs tabular-nums">{formatElapsed(now - since)}</span>
    </div>
  );
}

function foldedLabel(text: string, seconds: number | null): string {
  const title = thinkingTitle(text);
  if (title !== null) return title;
  return seconds === null ? "Thought" : `Thought for ${formatElapsed(seconds)}`;
}

export const ThinkingLine: ReasoningMessagePartComponent = ({ text, status }) => {
  const running = status.type === "running";
  const [since] = useState(currentSeconds);
  const [seenRunning] = useState(running);
  const [endedAt, setEndedAt] = useState<number | null>(null);
  const [open, setOpen] = useState(false);
  if (!running && seenRunning && endedAt === null) setEndedAt(currentSeconds());
  if (running) return <Thinking since={since} />;
  if (text.trim() === "") return null;
  const seconds = endedAt === null ? null : endedAt - since;
  return (
    <div>
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className={cn(LINE, "w-full text-left hover:text-foreground")}
      >
        <Mark moving={false} />
        <span>{foldedLabel(text, seconds)}</span>
      </button>
      {open && (
        <div data-testid="thinking-body" className="pl-5 text-xs text-muted-foreground">
          <MessageResponse>{text}</MessageResponse>
        </div>
      )}
    </div>
  );
};
