import { describe, expect, it } from "vitest";

import { shownStatus, toolsWithTasksRunning } from "./workLines";

describe("shownStatus", () => {
  it("shows a call the turn left running as stopped once the turn ended", () => {
    const ended = {
      ended: true,
      answeredLater: false,
      tasksRunning: new Set<string>(),
    };
    const answered = { ...ended, answeredLater: true };
    const tasked = { ...ended, tasksRunning: new Set(["run_control_tests_on_step"]) };
    expect([
      shownStatus("running", ended, ["build_strategy"]),
      shownStatus("running", { ...ended, ended: false }, ["build_strategy"]),
      shownStatus("waiting", answered, ["build_strategy"]),
      shownStatus("waiting", ended, ["build_strategy"]),
      shownStatus("empty", answered, ["build_strategy"]),
      shownStatus("running", tasked, ["run_control_tests_on_step"]),
      shownStatus("running", tasked, ["build_strategy"]),
    ]).toEqual([
      "stopped",
      "running",
      "stopped",
      "waiting",
      "empty",
      "running",
      "stopped",
    ]);
  });
});

describe("toolsWithTasksRunning", () => {
  const started = {
    type: "data-background-task-started",
    data: { taskId: "t1", toolName: "separate_controls", estimatedDurationSeconds: 60 },
  };
  const parked = { role: "assistant", parts: [started] };

  it("names the tool of a task no completion has closed", () => {
    const done = {
      role: "assistant",
      parts: [
        { type: "data-task-completed", data: { taskId: "t1", status: "success" } },
      ],
    };

    expect([
      [...toolsWithTasksRunning([parked], parked)],
      [...toolsWithTasksRunning([parked, done], parked)],
    ]).toEqual([["separate_controls"], []]);
  });
});
