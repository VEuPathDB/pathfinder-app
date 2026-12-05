import { describe, expect, it } from "vitest";
import type { WorkLine } from "@strategist/shared";

import { linesOf, shownStatus, summaryOf, toolsWithTasksRunning } from "./workLines";

function line(
  action: string,
  callIds: string[],
  status: WorkLine["status"] = "ok",
): WorkLine {
  return { action, reason: "", status, lookups: "", callIds };
}

function part(id: string, lines: WorkLine[]) {
  return { type: "data-work-lines", id, data: { lines } };
}

describe("linesOf", () => {
  it("reads the lines of every work-lines part in the message, in order", () => {
    const parts = [
      part("w1", [line("Counted a search", ["c1"])]),
      { type: "text", text: "Done." },
      part("w2", [line("Built the strategy", ["c2"])]),
    ];

    expect(linesOf(parts).map((each) => each.action)).toEqual([
      "Counted a search",
      "Built the strategy",
    ]);
  });

  it("keeps the later line of a call a resumed run settled", () => {
    const parts = [
      part("w1", [
        line("Counted a search", ["c1"]),
        line("Removed a step", ["c2"], "waiting"),
      ]),
      part("w2", [line("Removed step 2", ["c2"])]),
    ];

    expect(linesOf(parts).map((each) => [each.action, each.status])).toEqual([
      ["Counted a search", "ok"],
      ["Removed step 2", "ok"],
    ]);
  });

  it("keeps the lookups and calls a parked write folded in once it settles", () => {
    const parked: WorkLine = {
      action: "Removed a step",
      reason: "to drop it",
      status: "waiting",
      lookups: "looked up 4 searches",
      callIds: ["c1", "c2", "c3", "c4", "c5"],
    };
    const settled: WorkLine = {
      action: "Removed step 2",
      reason: "to drop it",
      status: "ok",
      lookups: "",
      callIds: ["c5"],
    };

    expect(linesOf([part("w1", [parked]), part("w2", [settled])])).toEqual([
      {
        ...settled,
        lookups: "looked up 4 searches",
        callIds: ["c1", "c2", "c3", "c4", "c5"],
      },
    ]);
  });

  it("skips a part that does not match its schema", () => {
    expect(linesOf([{ type: "data-work-lines", data: { lines: "none" } }])).toEqual([]);
  });
});

describe("summaryOf", () => {
  it("names the first action and how many steps follow", () => {
    const lines = [
      {
        ...line("Searched PlasmoDB: signal peptides", ["c1"]),
        result: "479 genes",
        reason: "to find secreted candidates",
      },
      line("Built the strategy", ["c2"]),
      line("Read 3 gene records", ["c3", "c4", "c5"]),
    ];

    expect(summaryOf(lines)).toBe(
      "Searched PlasmoDB: signal peptides, to find secreted candidates and 2 more steps",
    );
  });

  it("says one more step in the singular and nothing more for one line", () => {
    expect([
      summaryOf([line("A", ["c1"]), line("B", ["c2"])]),
      summaryOf([line("A", ["c1"])]),
    ]).toEqual(["A and 1 more step", "A"]);
  });
});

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
