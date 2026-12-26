import type { UIMessage } from "ai";

export interface RailActivity {
  notesCount: number;
  studyCount: number;
}

const PART_TO_KEY: Record<string, "notesCount" | "studyCount"> = {
  "data-draft-snapshot": "notesCount",
  "data-scratchpad-updated": "notesCount",
  "data-memory-retrieved": "notesCount",
  "data-memory-saved": "notesCount",
  "data-eda.analysis-state": "studyCount",
  "data-eda.subset-preview": "studyCount",
  "data-eda.viz": "studyCount",
  "data-eda.pca": "studyCount",
};

export function computeRailActivity(messages: readonly UIMessage[]): RailActivity {
  const activity: RailActivity = {
    notesCount: 0,
    studyCount: 0,
  };
  for (const message of messages) {
    for (const part of message.parts) {
      const key = PART_TO_KEY[part.type];
      if (key !== undefined) activity[key] += 1;
    }
  }
  return activity;
}
