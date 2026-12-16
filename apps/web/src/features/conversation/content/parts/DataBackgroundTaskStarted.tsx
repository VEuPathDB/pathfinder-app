"use client";

import {
  orderedLanes,
  taskLifecycle,
  type TaskCompletion,
  type TaskProgress,
} from "@veupathdb/assistant-client";
import { z } from "zod";
import type { BackgroundTaskStarted } from "@strategist/shared";

import { THREAD_BLOCK_GAP } from "@/components/ai-elements/rhythm";
import { TaskRow, type TaskOutcome } from "@/features/conversation/thread/TaskRow";
import { humanizeToolName } from "@/features/conversation/toolNames";

import { useChatHelpers } from "../../runtime/chatHelpersContext";
import { taskResult } from "../../thread/taskExhibit";
import { DataEdaPca } from "./DataEdaPca";
import { DataEdaViz } from "./DataEdaViz";
import { SeparationSketch } from "./SeparationSketch";
import { taskFigureParts } from "./taskFigures";

const laneSchema = z.object({ variantId: z.string() });

/** The lane a progress payload names, or null when the task runs one sequence. */
function laneOf(progress: TaskProgress): string | null {
  return laneSchema.safeParse(progress.toolSpecific).data?.variantId ?? null;
}

export function DataBackgroundTaskStarted({ data }: { data: BackgroundTaskStarted }) {
  const chat = useChatHelpers();
  const { lanes, completed } = taskLifecycle(chat.messages, data.taskId, { laneOf });

  const tool =
    data.label != null && data.label !== ""
      ? data.label
      : humanizeToolName(data.toolName);
  const result =
    completed?.status === "success" ? taskResult(chat.messages, data.taskId) : null;
  const figures =
    completed?.status === "success" ? taskFigureParts(chat.messages, data.taskId) : [];
  const rows = orderedLanes(lanes).map(([lane, progress], index) => (
    <TaskRow
      key={lane ?? "task"}
      label={lane === null ? tool : `${tool} - ${lane}`}
      percent={completed === null ? (progress?.percent ?? null) : 1}
      message={progress?.message ?? null}
      estimatedSeconds={lane === null ? data.estimatedDurationSeconds : null}
      outcome={outcomeOf(completed)}
      error={index === 0 ? (completed?.error ?? null) : null}
      summary={index === 0 ? (result?.summary ?? null) : null}
    />
  ));
  return (
    <div
      data-testid="data-background-task-started"
      className={`flex flex-col ${THREAD_BLOCK_GAP}`}
    >
      {completed === null ? (
        <>
          {rows}
          {data.toolName === "separate_controls" && (
            <SeparationSketch taskId={data.taskId} />
          )}
        </>
      ) : (
        <div
          data-testid="data-task-completed"
          className={`flex flex-col ${THREAD_BLOCK_GAP}`}
        >
          {rows}
          {figures.map((fig, index) =>
            fig.kind === "viz" ? (
              <DataEdaViz key={`viz-${String(index)}`} data={fig.data} inlineForTask />
            ) : (
              <DataEdaPca key={`pca-${String(index)}`} data={fig.data} inlineForTask />
            ),
          )}
        </div>
      )}
    </div>
  );
}

function outcomeOf(completed: TaskCompletion | null): TaskOutcome {
  if (completed === null) return "running";
  return completed.status === "success" ? "success" : "failure";
}
