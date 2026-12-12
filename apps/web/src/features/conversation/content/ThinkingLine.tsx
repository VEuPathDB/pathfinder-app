"use client";

import {
  useAui,
  useAuiState,
  type ReasoningMessagePartComponent,
} from "@assistant-ui/react";
import { useState, type ReactElement } from "react";
import { z } from "zod";
import type { ModelProvider } from "@strategist/shared";

import { MessageResponse } from "@/components/ai-elements/message";
import { textOnlyRemarkPlugins } from "@/lib/markdown/htmlAsText";
import { cn } from "@/lib/utils/cn";

import { selectThoughtLive, THINKING_LABEL } from "./liveLine";
import { useLiveSince } from "./liveClock";
import { ModelLine } from "./ModelLine";
import { statusLineWith, useNowSeconds } from "./statusClock";
import { useChatHelpers } from "../runtime/chatHelpersContext";
import { thoughtHeading } from "./thoughtHeading";
import { shownProvider, turnModelOf } from "./turnModel";
import { drawsNothing, thoughtRun } from "./thoughtRun";
import { CollapsibleTraceItem, useTurnActivityCollapsed } from "./turnActivityContext";

const LINE = "flex min-h-6 items-baseline gap-2 text-sm text-muted-foreground";

export function Thinking({
  since,
  provider,
}: {
  since: number;
  provider: ModelProvider | null;
}): ReactElement {
  const now = useNowSeconds();
  return (
    <div data-testid="thinking-line" className={LINE}>
      <ModelLine
        provider={provider}
        moving
        text={statusLineWith(THINKING_LABEL, now - since)}
      />
    </div>
  );
}

export function Thought({
  texts,
  provider,
}: {
  texts: readonly string[];
  provider: ModelProvider | null;
}): ReactElement {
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
        <ModelLine provider={provider} moving={false} text={title} />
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
  const since = useLiveSince();
  const run = useThoughtRun();
  const collapsed = useTurnActivityCollapsed();
  const provider = useAuiState((s) => shownProvider(turnModelOf(s.message.content)));
  const thoughtLive = useAuiState((s) => selectThoughtLive(s.message));
  if (status.type === "running" && thoughtLive) {
    return <Thinking since={since} provider={provider} />;
  }
  if (run === null) return null;
  return (
    <CollapsibleTraceItem collapsed={collapsed}>
      <Thought texts={run} provider={provider} />
    </CollapsibleTraceItem>
  );
};
