import type { UIMessage } from "ai";

export interface RailActivity {
  strategyActivityCount: number;
  studyCount: number;
  hasUserMessage: boolean;
}

const PART_TO_KEY: Record<string, "strategyActivityCount" | "studyCount"> = {
  "data-draft-snapshot": "strategyActivityCount",
  "data-background-task-started": "strategyActivityCount",
  "data-scratchpad-updated": "strategyActivityCount",
  "data-memory-retrieved": "strategyActivityCount",
  "data-memory-saved": "strategyActivityCount",
  "data-eda.analysis-state": "studyCount",
  "data-eda.subset-preview": "studyCount",
  "data-eda.viz": "studyCount",
};

export function computeRailActivity(messages: readonly UIMessage[]): RailActivity {
  const activity: RailActivity = {
    strategyActivityCount: 0,
    studyCount: 0,
    hasUserMessage: false,
  };
  for (const message of messages) {
    if (message.role === "user") activity.hasUserMessage = true;
    for (const part of message.parts) {
      const key = PART_TO_KEY[part.type];
      if (key !== undefined) activity[key] += 1;
    }
  }
  return activity;
}
