"use client";

import type { ReasoningMessagePartComponent } from "@assistant-ui/react";
import { useState, type ReactElement } from "react";

import { MessageResponse } from "@/components/ai-elements/message";
import { textOnlyRemarkPlugins } from "@/lib/markdown/htmlAsText";
import { cn } from "@/lib/utils/cn";

import { currentSeconds, formatElapsed, useNowSeconds } from "./statusClock";
import { thoughtHeading } from "./thoughtHeading";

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

export const ThinkingLine: ReasoningMessagePartComponent = ({ text, status }) => {
  const running = status.type === "running";
  const [since] = useState(currentSeconds);
  const [open, setOpen] = useState(false);
  if (running) return <Thinking since={since} />;
  if (text.trim() === "") return null;
  const { title, body } = thoughtHeading([text]);
  return (
    <div>
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className={cn(LINE, "w-full text-left hover:text-foreground")}
      >
        <Mark moving={false} />
        <span>{title ?? "Thought"}</span>
      </button>
      {open && (
        <div data-testid="thinking-body" className="pl-5 text-xs text-muted-foreground">
          <MessageResponse remarkPlugins={textOnlyRemarkPlugins}>
            {body}
          </MessageResponse>
        </div>
      )}
    </div>
  );
};
