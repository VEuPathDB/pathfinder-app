"use client";

import {
  useAui,
  useAuiState,
  type ReasoningMessagePartComponent,
} from "@assistant-ui/react";
import { ChevronRight } from "lucide-react";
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
import { drawsNothing, isLatestThoughtRun, thoughtRun } from "./thoughtRun";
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

export function Thought({
  texts,
  isLatest = true,
}: {
  texts: readonly string[];
  isLatest?: boolean;
}): ReactElement {
  const [open, setOpen] = useState(isLatest);
  const [prevLatest, setPrevLatest] = useState(isLatest);
  const [manual, setManual] = useState(false);
  if (isLatest !== prevLatest) {
    setPrevLatest(isLatest);
    if (!manual) setOpen(isLatest);
  }
  const { title, body } = thoughtHeading(texts);
  const toggle = () => {
    setManual(true);
    setOpen(!open);
  };
  return (
    <div
      data-testid="thought"
      className="rounded-r-md border-l-2 border-primary/30 bg-muted/25 py-1.5 pl-3 pr-2.5"
    >
      <button
        type="button"
        aria-expanded={open}
        onClick={toggle}
        className={cn(
          LINE,
          "w-full justify-between gap-2 text-left font-semibold text-foreground",
        )}
      >
        <ModelLine moving={false} text={title} />
        <ChevronRight
          aria-hidden
          className={cn(
            "size-3.5 shrink-0 text-foreground/60 transition-transform",
            open && "rotate-90",
          )}
        />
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

function useThoughtState(): { run: string[] | null; isLatest: boolean } {
  const aui = useAui();
  const chat = useChatHelpers();
  const { index } = PART_AT.parse(aui.part.query);
  const parts = useAuiState((s) => s.message.content);
  const live = useAuiState((s) => s.message.status?.type === "running");
  const quiet = (part: Parameters<typeof drawsNothing>[0]) =>
    drawsNothing(part, chat.messages);
  return {
    run: thoughtRun(parts, index, live ? parts.length - 1 : -1, quiet),
    isLatest: isLatestThoughtRun(parts, index, quiet),
  };
}

export const ThinkingLine: ReasoningMessagePartComponent = ({ status }) => {
  const since = useLiveSince();
  const { run, isLatest } = useThoughtState();
  const collapsed = useTurnActivityCollapsed();
  const thoughtLive = useAuiState((s) => selectThoughtLive(s.message));
  if (status.type === "running" && thoughtLive) {
    return <Thinking since={since} />;
  }
  if (run === null) return null;
  return (
    <CollapsibleTraceItem collapsed={collapsed}>
      <Thought texts={run} isLatest={isLatest} />
    </CollapsibleTraceItem>
  );
};
