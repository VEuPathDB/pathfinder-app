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

import { selectThoughtLive, THINKING_LABEL } from "./liveLine";
import { useLiveSince } from "./liveClock";
import { ModelLine } from "./ModelLine";
import { statusLineWith, useNowSeconds } from "./statusClock";
import { useChatHelpers } from "../runtime/chatHelpersContext";
import { thoughtHeading } from "./thoughtHeading";
import { drawsNothing, thoughtRun } from "./thoughtRun";
import { CollapsibleTraceItem, useTurnActivityCollapsed } from "./turnActivityContext";

const LINE = "flex min-h-6 items-center gap-2 text-sm text-foreground/85";

export function Thinking({ since }: { since: number }): ReactElement {
  const now = useNowSeconds();
  return (
    <div data-testid="thinking-line" className={LINE}>
      <ModelLine moving text={statusLineWith(THINKING_LABEL, now - since)} />
    </div>
  );
}

export function Thought({ texts }: { texts: readonly string[] }): ReactElement {
  const [open, setOpen] = useState(true);
  const { title, body } = thoughtHeading(texts);
  return (
    <div
      data-testid="thought"
      className="rounded-r-md border-l-2 border-primary/40 bg-muted/40 py-2 pl-3 pr-2.5"
    >
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className={cn(LINE, "w-full text-left font-medium text-foreground")}
      >
        <ModelLine moving={false} text={title} />
      </button>
      {open && body !== "" && (
        <div
          data-testid="thinking-body"
          className="mt-1.5 pl-5 text-sm leading-relaxed text-foreground/90"
        >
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
  const since = useLiveSince();
  const run = useThoughtRun();
  const collapsed = useTurnActivityCollapsed();
  const thoughtLive = useAuiState((s) => selectThoughtLive(s.message));
  if (status.type === "running" && thoughtLive) {
    return <Thinking since={since} />;
  }
  if (run === null) return null;
  return (
    <CollapsibleTraceItem collapsed={collapsed}>
      <Thought texts={run} />
    </CollapsibleTraceItem>
  );
};
