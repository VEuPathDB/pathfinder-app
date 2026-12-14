"use client";

import { useAuiState } from "@assistant-ui/react";

import { selectStatusLabel } from "./liveLine";
import { useLiveSince } from "./liveClock";
import { ModelLine } from "./ModelLine";
import { statusLineWith, useNowSeconds } from "./statusClock";

export function AssistantThinkingPlaceholder() {
  const label = useAuiState((s) => selectStatusLabel(s.message));
  const since = useLiveSince();
  const now = useNowSeconds();
  if (label === null) return null;
  return (
    <div data-testid="assistant-status" className="py-0.5 text-sm text-foreground/85">
      <ModelLine moving text={statusLineWith(label, now - since)} />
    </div>
  );
}
