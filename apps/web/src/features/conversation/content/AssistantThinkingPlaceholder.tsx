"use client";

import { useAuiState } from "@assistant-ui/react";

import { TimelineRow } from "../thread/TimelineRow";
import { selectStatusLabel } from "./liveLine";
import { useLiveSince } from "./liveClock";
import { ModelLine, ThinkingIcon } from "./ModelLine";
import { statusLineWith, useNowSeconds } from "./statusClock";

export function AssistantThinkingPlaceholder() {
  const label = useAuiState((s) => selectStatusLabel(s.message));
  const since = useLiveSince();
  const now = useNowSeconds();
  if (label === null) return null;
  return (
    <TimelineRow
      testId="assistant-status"
      tone="thought"
      icon={<ThinkingIcon />}
      title={<ModelLine moving text={statusLineWith(label, now - since)} />}
    />
  );
}
