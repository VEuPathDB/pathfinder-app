"use client";

import { useAuiState } from "@assistant-ui/react";
import { createContext, useContext, useState, type ReactNode } from "react";

import { selectLastChange } from "./liveLine";
import { currentSeconds } from "./statusClock";

const LiveSince = createContext<number | null>(null);

export function LiveClockProvider({ children }: { children: ReactNode }) {
  const parts = useAuiState((s) => selectLastChange(s.message));
  const [seen, setSeen] = useState(parts);
  const [since, setSince] = useState(currentSeconds);
  if (parts !== seen) {
    setSeen(parts);
    setSince(currentSeconds());
  }
  return <LiveSince.Provider value={since}>{children}</LiveSince.Provider>;
}

export function useLiveSince(): number {
  const since = useContext(LiveSince);
  if (since === null) throw new Error("A live line draws inside LiveClockProvider.");
  return since;
}
