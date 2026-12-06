"use client";

import { useAuiState } from "@assistant-ui/react";

import { selectStatusLabel } from "./liveLine";
import { useLiveSince } from "./liveClock";
import { ModelLine } from "./ModelLine";
import { statusLineWith, useNowSeconds } from "./statusClock";
import { shownProvider, turnModelOf } from "./turnModel";

export function AssistantThinkingPlaceholder() {
  const label = useAuiState((s) => selectStatusLabel(s.message));
  const provider = useAuiState((s) =>
    s.message.status?.type === "running"
      ? shownProvider(turnModelOf(s.message.content))
      : null,
  );
  const since = useLiveSince();
  const now = useNowSeconds();
  if (label === null) return null;
  return (
    <div data-testid="assistant-status" className="py-0.5">
      <ModelLine provider={provider} moving text={statusLineWith(label, now - since)} />
    </div>
  );
}
