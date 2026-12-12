import type { FunctionComponent } from "react";

import { DataBackgroundTaskStarted } from "./parts/DataBackgroundTaskStarted";
import { DataMemoryRetrieved } from "./parts/DataMemoryRetrieved";
import { DataMemorySaved } from "./parts/DataMemorySaved";
import { DataTurnFailed } from "./parts/DataTurnFailed";
import { DataTurnStopped } from "./parts/DataTurnStopped";
import { DataTurnWithdrawn } from "./parts/DataTurnWithdrawn";
import type { DataPartComponentMap } from "./dataPartComponentMap";

/** The one component every non-drawing kind points at. */
export const noRender: FunctionComponent<{ data: unknown }> = () => null;

/** Parts any assistant emits: turn state, usage, tasks, memory. */
export type CoreDataPartKind =
  | "data-background-task-started"
  | "data-task-progress"
  | "data-task-completed"
  | "data-memory-retrieved"
  | "data-memory-saved"
  | "data-conversation-title"
  | "data-scratchpad-updated"
  | "data-turn-usage"
  | "data-turn-status"
  | "data-turn-stopped"
  | "data-turn-failed"
  | "data-turn-withdrawn"
  | "data-reply-links"
  | "data-lead-usage"
  | "data-tool-summary"
  | "data-tool-approval"
  | "data-user-question-answers"
  | "data-research.sources";

export const coreDataPartComponents: DataPartComponentMap<CoreDataPartKind> = {
  "data-background-task-started": DataBackgroundTaskStarted,
  // The task row renders a task's progress and outcome from the message.
  "data-task-progress": noRender,
  "data-task-completed": noRender,
  "data-memory-retrieved": DataMemoryRetrieved,
  "data-memory-saved": DataMemorySaved,
  "data-conversation-title": noRender,
  "data-scratchpad-updated": noRender,
  "data-turn-usage": noRender,
  "data-turn-status": noRender,
  "data-turn-stopped": DataTurnStopped,
  "data-turn-failed": DataTurnFailed,
  "data-turn-withdrawn": DataTurnWithdrawn,
  "data-reply-links": noRender,
  "data-lead-usage": noRender,
  // The trace reads the line; the thread never draws it as a part of its own.
  "data-tool-summary": noRender,
  "data-tool-approval": noRender,
  // The consult answers travel back to the backend and draw nothing.
  "data-user-question-answers": noRender,
  "data-research.sources": noRender,
};
