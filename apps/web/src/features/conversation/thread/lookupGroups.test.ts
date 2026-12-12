import { describe, expect, it } from "vitest";
import type { WorkLine } from "@strategist/shared";
import type { UIMessage } from "ai";

import { resolveCrossPartLookupRun, splitWorkLinesWithLookups } from "./lookupGroups";
import type { TraceRowView } from "./traceTypes";
import type { TurnEnd } from "./workLines";

const END: TurnEnd = {
  ended: true,
  answeredLater: false,
  tasksRunning: new Set(),
};

function call(
  toolCallId: string,
  toolName: string,
  status: TraceRowView["status"] = "ok",
): [string, TraceRowView] {
  return [
    toolCallId,
    {
      key: toolCallId,
      toolCallId,
      toolName,
      status,
      action: toolName,
      result: null,
      errorText: null,
      input: {},
      output: {},
    },
  ];
}

function line(id: string, action: string, status: WorkLine["status"] = "ok"): WorkLine {
  return { action, result: null, reason: null, status, callIds: [id] };
}

describe("splitWorkLinesWithLookups", () => {
  const calls = new Map([
    call("c1", "get_record_types"),
    call("c2", "search_for_searches"),
    call("c3", "probe_search"),
    call("c4", "get_search_overview"),
  ]);

  it("folds runs of 2+ completed catalog lookups while keeping single lookups and science tools separate", () => {
    const segments = splitWorkLinesWithLookups(
      [
        line("c1", "Record types"),
        line("c2", "Find searches"),
        line("c3", "Probe search"),
        line("c4", "Single overview"),
      ],
      calls,
      END,
      { showRaw: false },
    );

    expect(
      segments.map((s) =>
        s.kind === "cluster" ? `cluster:${s.lines.length}` : s.line.action,
      ),
    ).toEqual(["cluster:2", "Probe search", "Single overview"]);
  });

  it("never folds running or failed catalog lookups or when showRaw is enabled", () => {
    const failedCalls = new Map([
      call("c1", "get_record_types"),
      call("c2", "search_for_searches", "error"),
    ]);
    const lines = [line("c1", "Record types"), line("c2", "Find searches", "failed")];

    expect(
      splitWorkLinesWithLookups(lines, failedCalls, END, { showRaw: false }).map(
        (s) => s.kind,
      ),
    ).toEqual(["line", "line"]);
    expect(
      splitWorkLinesWithLookups(lines, calls, END, { showRaw: true }).map(
        (s) => s.kind,
      ),
    ).toEqual(["line", "line"]);
  });
});

describe("resolveCrossPartLookupRun", () => {
  const calls = new Map([
    call("c1", "get_record_types"),
    call("c2", "search_for_searches"),
    call("c3", "build_strategy"),
  ]);

  it("merges adjacent catalog data-work-lines parts separated only by tool/summary parts", () => {
    const l1 = [line("c1", "Record types")];
    const l2 = [line("c2", "Find searches")];
    const l3 = [line("c3", "Build strategy")];
    const parts: UIMessage["parts"] = [
      {
        type: "tool-get_record_types",
        toolCallId: "c1",
        state: "output-available",
        input: {},
        output: {},
      },
      {
        type: "data-work-lines",
        id: "w1",
        data: { lines: l1 },
      },
      { type: "data-tool-summary", id: "ts1", data: {} },
      {
        type: "tool-search_for_searches",
        toolCallId: "c2",
        state: "output-available",
        input: {},
        output: {},
      },
      {
        type: "data-work-lines",
        id: "w2",
        data: { lines: l2 },
      },
      { type: "reasoning", text: "Evaluating results" },
      {
        type: "data-work-lines",
        id: "w3",
        data: { lines: l3 },
      },
    ];

    expect(
      resolveCrossPartLookupRun(parts, l1, calls, END, { showRaw: false }),
    ).toEqual({
      mode: "cluster",
      lines: [...l1, ...l2],
    });
    expect(
      resolveCrossPartLookupRun(parts, l2, calls, END, { showRaw: false }),
    ).toEqual({
      mode: "skip",
    });
    expect(
      resolveCrossPartLookupRun(parts, l3, calls, END, { showRaw: false }),
    ).toEqual({
      mode: "normal",
    });
  });
});
