"use client";

import {
  useAui,
  useAuiState,
  type ReasoningMessagePartComponent,
} from "@assistant-ui/react";
import dynamic from "next/dynamic";
import { useState, type ReactElement } from "react";
import { z } from "zod";

import { textOnlyRemarkPlugins } from "@/lib/markdown/htmlAsText";

// Always pass loading on App Router next/dynamic so suspension stays local;
// without it, React hides AppShellLayout and resets motion message entrances.
const MessageResponse = dynamic(
  () =>
    import("@/components/ai-elements/message-response").then(
      (module) => module.MessageResponse,
    ),
  { loading: () => null },
);

import { TimelineRow } from "../thread/TimelineRow";
import { selectThoughtLive, THINKING_LABEL } from "./liveLine";
import { useLiveSince } from "./liveClock";
import { ModelLine, ThinkingIcon } from "./ModelLine";
import { statusLineWith, useNowSeconds } from "./statusClock";
import { useChatHelpers } from "../runtime/chatHelpersContext";
import { thoughtHeading } from "./thoughtHeading";
import { drawsNothing, isLatestThoughtRun, thoughtRun } from "./thoughtRun";
import { CollapsibleTraceItem, useTurnActivityCollapsed } from "./turnActivityContext";

export function Thinking({ since }: { since: number }): ReactElement {
  const now = useNowSeconds();
  return (
    <TimelineRow
      testId="thinking-line"
      tone="thought"
      icon={<ThinkingIcon />}
      title={<ModelLine moving text={statusLineWith(THINKING_LABEL, now - since)} />}
    />
  );
}

export function Thought({
  texts,
  autoOpen = false,
}: {
  texts: readonly string[];
  autoOpen?: boolean;
}): ReactElement {
  const [open, setOpen] = useState(autoOpen);
  const [prevAutoOpen, setPrevAutoOpen] = useState(autoOpen);
  const [manual, setManual] = useState(false);
  if (autoOpen !== prevAutoOpen) {
    setPrevAutoOpen(autoOpen);
    if (!manual) setOpen(autoOpen);
  }
  const { title, body } = thoughtHeading(texts);
  const toggle = () => {
    setManual(true);
    setOpen(!open);
  };
  return (
    <TimelineRow
      testId="thought"
      tone="thought"
      icon={<ThinkingIcon />}
      open={open}
      onToggle={toggle}
      title={<ModelLine moving={false} text={title} />}
    >
      {open && body !== "" && (
        <div
          data-testid="thinking-body"
          className="text-sm leading-relaxed text-foreground/80"
        >
          <MessageResponse remarkPlugins={textOnlyRemarkPlugins}>
            {body}
          </MessageResponse>
        </div>
      )}
    </TimelineRow>
  );
}

const PART_AT = z.object({ type: z.literal("index"), index: z.number() });

function useThoughtState(): { run: string[] | null; autoOpen: boolean } {
  const aui = useAui();
  const chat = useChatHelpers();
  const { index } = PART_AT.parse(aui.part.query);
  const parts = useAuiState((s) => s.message.content);
  const live = useAuiState((s) => s.message.status?.type === "running");
  const quiet = (part: Parameters<typeof drawsNothing>[0]) =>
    drawsNothing(part, chat.messages);
  return {
    run: thoughtRun(parts, index, live ? parts.length - 1 : -1, quiet),
    autoOpen: live && isLatestThoughtRun(parts, index, quiet),
  };
}

export const ThinkingLine: ReasoningMessagePartComponent = ({ status }) => {
  const since = useLiveSince();
  const { run, autoOpen } = useThoughtState();
  const collapsed = useTurnActivityCollapsed();
  const thoughtLive = useAuiState((s) => selectThoughtLive(s.message));
  if (status.type === "running" && thoughtLive) {
    return <Thinking since={since} />;
  }
  if (run === null) return null;
  return (
    <CollapsibleTraceItem collapsed={collapsed}>
      <Thought texts={run} autoOpen={autoOpen} />
    </CollapsibleTraceItem>
  );
};
