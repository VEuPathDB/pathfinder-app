/**
 * @vitest-environment jsdom
 */
import { describe, it, expect, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";

vi.mock("@/lib/components/charts/echartsRegistry", () => ({
  initChart: () => ({
    setOption: vi.fn(),
    resize: vi.fn(),
    dispose: vi.fn(),
    isDisposed: () => false,
  }),
}));

import type { UIMessage } from "ai";
import type {
  BackgroundTaskStarted,
  TaskCompleted,
  TaskProgressChunk,
} from "@strategist/shared";

import {
  ChatHelpersProvider,
  type ChatHelpers,
} from "../../runtime/chatHelpersContext";
import { EDA_VOLCANO_VIZ_FIXTURE } from "./edaPartFixtures";
import { DataBackgroundTaskStarted } from "./DataBackgroundTaskStarted";

const STARTED = {
  taskId: "t1",
  toolName: "run_control_tests_on_step",
  estimatedDurationSeconds: 120,
} as const;

function progressPart(data: TaskProgressChunk): UIMessage["parts"][number] {
  return { type: "data-task-progress", data };
}

function completedPart(data: TaskCompleted): UIMessage["parts"][number] {
  return { type: "data-task-completed", data };
}

/** Chat helpers whose every call is recorded, so the card can be held to none. */
function makeChat(
  parts: UIMessage["parts"][number][],
  later: UIMessage[] = [],
  started: BackgroundTaskStarted = STARTED,
): ChatHelpers {
  return {
    id: "conv-1",
    messages: [
      {
        id: "m1",
        role: "assistant",
        parts: [
          { type: "data-background-task-started", data: started },
          ...parts,
        ] as UIMessage["parts"],
      },
      ...later,
    ],
    status: "ready",
    error: undefined,
    setMessages: vi.fn(),
    sendMessage: vi.fn(async () => {}),
    regenerate: vi.fn(async () => {}),
    stop: vi.fn(async () => {}),
    addToolResult: vi.fn(async () => {}),
    addToolOutput: vi.fn(async () => {}),
    addToolApprovalResponse: vi.fn(),
    clearError: vi.fn(),
  };
}

/** The names of the chat helpers the card called. */
function calledHelpers(chat: ChatHelpers): string[] {
  return Object.entries(chat)
    .filter(([, value]) => vi.isMockFunction(value) && value.mock.calls.length > 0)
    .map(([name]) => name);
}

function renderCard(
  parts: UIMessage["parts"][number][],
  options: {
    later?: UIMessage[];
    started?: BackgroundTaskStarted;
  } = {},
) {
  const started = options.started ?? STARTED;
  const chat = makeChat(parts, options.later ?? [], started);
  const ui = (
    <ChatHelpersProvider value={chat}>
      <DataBackgroundTaskStarted data={started} />
    </ChatHelpersProvider>
  );
  return { ...render(ui), ui, chat };
}

describe("DataBackgroundTaskStarted", () => {
  it("draws one task row named by the tool, with the estimate the wire gave", () => {
    renderCard([]);
    const card = screen.getByTestId("data-background-task-started");
    expect(card).toHaveTextContent("Run control tests");
    expect(screen.getByTestId("task-row-elapsed")).toHaveTextContent("~120 s");
  });

  it("prefers the wire label over the static tool name", () => {
    renderCard([], {
      started: {
        taskId: "t1",
        toolName: "run_study_comparison",
        estimatedDurationSeconds: 120,
        label: "Differential expression: Egg vs Miracidia",
      },
    });
    expect(screen.getByTestId("data-background-task-started")).toHaveTextContent(
      "Differential expression: Egg vs Miracidia",
    );
  });

  it("suffixes the wire label with the lane on a fan-out task", () => {
    renderCard(
      [
        progressPart({
          taskId: "t1",
          percent: 0.4,
          message: "Trying v1",
          toolSpecific: { variantId: "v1" },
        }),
      ],
      {
        started: {
          taskId: "t1",
          toolName: "optimize_search_parameters",
          estimatedDurationSeconds: 900,
          label: "Optimize parameters: TMHMM",
        },
      },
    );
    expect(screen.getByTestId("task-row")).toHaveTextContent(
      "Optimize parameters: TMHMM - v1",
    );
  });

  it("falls back to the humanized tool name when the wire label is null", () => {
    renderCard([], {
      started: {
        taskId: "t1",
        toolName: "run_study_comparison",
        estimatedDurationSeconds: 120,
        label: null,
      },
    });
    expect(screen.getByTestId("data-background-task-started")).toHaveTextContent(
      "Run differential expression",
    );
  });

  it("falls back to the humanized tool name when the wire label is empty", () => {
    renderCard([], {
      started: {
        taskId: "t1",
        toolName: "run_study_comparison",
        estimatedDurationSeconds: 120,
        label: "",
      },
    });
    expect(screen.getByTestId("data-background-task-started")).toHaveTextContent(
      "Run differential expression",
    );
  });

  it("drives the progress bar from the message's own progress part", () => {
    renderCard([
      progressPart({ taskId: "t1", percent: 0.6, message: "Comparing controls" }),
    ]);
    expect(screen.getByText("Comparing controls")).toBeInTheDocument();
    expect(screen.getByTestId("task-row-status")).toHaveTextContent("60%");
    expect(screen.getByTestId("progress-bar-fill")).toHaveStyle({ width: "60%" });
  });

  it("reads Completed and keeps its bar once the job succeeds", () => {
    renderCard([
      progressPart({ taskId: "t1", percent: 0.6, message: "Comparing controls" }),
      completedPart({ taskId: "t1", status: "success" }),
    ]);
    const completed = screen.getByTestId("data-task-completed");
    expect(screen.getByTestId("task-row-status")).toHaveTextContent("Completed");
    expect(within(completed).getByTestId("progress-bar-fill")).toHaveStyle({
      width: "100%",
    });
    expect(screen.queryByText("Comparing controls")).toBeNull();
  });

  it("renders a failed completion with the worker's error text", () => {
    renderCard([
      completedPart({
        taskId: "t1",
        status: "failed",
        error: "WDK rejected the search",
      }),
    ]);
    const completed = screen.getByTestId("data-task-completed");
    expect(screen.getByTestId("task-row-status")).toHaveTextContent("Failed");
    expect(completed).toHaveTextContent("WDK rejected the search");
  });

  it("puts no call JSON on the page in any state", () => {
    const { container } = renderCard([
      progressPart({ taskId: "t1", percent: 0.6, message: "Comparing controls" }),
      completedPart({ taskId: "t1", status: "success" }),
    ]);
    expect(container.textContent).not.toContain("{");
    expect(container.textContent).toContain("Run control tests");
  });

  it("ignores parts that belong to another task", () => {
    renderCard([
      progressPart({ taskId: "other", percent: 0.9, message: "Not this task" }),
      completedPart({ taskId: "other", status: "success" }),
    ]);
    expect(screen.queryAllByText("Not this task")).toHaveLength(0);
    expect(screen.queryAllByTestId("data-task-completed")).toHaveLength(0);
    expect(screen.getByTestId("task-row-status").textContent).toBe("Queued");
  });

  it("draws one row per lane, ordered by lane, when the task fans out", () => {
    renderCard([
      progressPart({
        taskId: "t1",
        percent: 0.5,
        message: "Trying v2",
        toolSpecific: { variantId: "v2" },
      }),
      progressPart({
        taskId: "t1",
        percent: 0.2,
        message: "Trying v1",
        toolSpecific: { variantId: "v1" },
      }),
      progressPart({
        taskId: "t1",
        percent: 0.9,
        message: "Trying v2 again",
        toolSpecific: { variantId: "v2" },
      }),
    ]);

    const rows = screen.getAllByTestId("task-row");
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveTextContent("v1");
    expect(rows[0]).toHaveTextContent("20%");
    expect(rows[1]).toHaveTextContent("v2");
    expect(rows[1]).toHaveTextContent("90%");
  });

  it("spaces its lanes with the one paragraph gap the rows no longer carry", () => {
    renderCard([
      progressPart({
        taskId: "t1",
        percent: 0.5,
        message: "Trying v2",
        toolSpecific: { variantId: "v2" },
      }),
      progressPart({
        taskId: "t1",
        percent: 0.2,
        message: "Trying v1",
        toolSpecific: { variantId: "v1" },
      }),
    ]);

    const card = screen.getByTestId("data-background-task-started");
    expect(card.className.split(/\s+/)).toContain("gap-4");
    expect(screen.getAllByTestId("task-row")[0]?.className).toBe("");
  });

  it("keeps a single row for a task that runs one sequence", () => {
    renderCard([
      progressPart({ taskId: "t1", percent: 0.4, message: "Comparing controls" }),
    ]);

    expect(screen.getAllByTestId("task-row")).toHaveLength(1);
  });

  it("marks every lane completed once the task finishes", () => {
    renderCard([
      progressPart({
        taskId: "t1",
        percent: 0.5,
        message: "Trying v1",
        toolSpecific: { variantId: "v1" },
      }),
      progressPart({
        taskId: "t1",
        percent: 0.6,
        message: "Trying v2",
        toolSpecific: { variantId: "v2" },
      }),
      completedPart({ taskId: "t1", status: "success" }),
    ]);

    const statuses = screen
      .getAllByTestId("task-row-status")
      .map((node) => node.textContent);
    expect(statuses).toEqual(["Completed", "Completed"]);
  });

  it("draws an unfinished task from its parts and drives the thread nowhere", async () => {
    const fetchCalls = vi.fn();
    vi.stubGlobal("fetch", fetchCalls);
    const { rerender, ui, chat } = renderCard([
      progressPart({ taskId: "t1", percent: 0.4, message: "Comparing controls" }),
    ]);

    rerender(ui);
    await Promise.resolve();

    expect(screen.getByTestId("task-row-status")).toHaveTextContent("40%");
    expect(calledHelpers(chat)).toEqual([]);
    expect(fetchCalls).not.toHaveBeenCalled();
  });
});

const EXHIBIT = {
  taskId: "t1",
  toolCallId: "call_1",
  targetLabel: "Genes by Molecular Weight",
  targetEstimatedSize: 132,
  positive: { controlsCount: 3, intersectionCount: 2, recall: 2 / 3 },
};

function exhibitPart(): UIMessage["parts"][number] {
  return {
    type: "data-control-test-results",
    data: EXHIBIT,
  };
}

function summaryPart(summary: string): UIMessage["parts"][number] {
  return {
    type: "data-tool-summary",
    data: {
      toolCallId: "call_1",
      action: "Tested a step on controls",
      result: summary,
      status: "ok",
    },
  };
}

describe("a completed task points at its exhibit", () => {
  it("links to no exhibit, because the exhibit reads under the row", () => {
    renderCard([completedPart({ taskId: "t1", status: "success" }), exhibitPart()]);
    expect(screen.queryAllByRole("link")).toHaveLength(0);
  });

  it("reads the tool's own line in place of Completed", () => {
    renderCard([
      completedPart({ taskId: "t1", status: "success" }),
      exhibitPart(),
      summaryPart("2 of 3 positive controls recovered"),
    ]);
    expect(screen.getByTestId("task-row-status")).toHaveTextContent(
      "2 of 3 positive controls recovered",
    );
  });

  it("offers no link while the task still runs", () => {
    renderCard([]);
    expect(screen.queryAllByRole("link")).toHaveLength(0);
  });

  it("offers no link for a task whose turn wrote only prose", () => {
    renderCard([completedPart({ taskId: "t1", status: "success" })], {
      later: [
        {
          id: "m2",
          role: "assistant",
          parts: [
            { type: "text", text: "Control tests finished." },
          ] as UIMessage["parts"],
        },
      ],
    });
    expect(screen.queryAllByRole("link")).toHaveLength(0);
  });

  it("offers no link for a task that failed", () => {
    renderCard([
      completedPart({ taskId: "t1", status: "failed", error: "boom" }),
      exhibitPart(),
    ]);
    expect(screen.queryAllByRole("link")).toHaveLength(0);
  });
});

describe("a separation run sketches what it is building", () => {
  const SEPARATION = {
    taskId: "t1",
    toolName: "separate_controls",
    estimatedDurationSeconds: 300,
  } as const;
  const measured = progressPart({
    taskId: "t1",
    percent: 0.4,
    message: "GenesByGoTerm: 42 of 80 positives, 0 of 40 negatives, 637 genes",
    toolSpecific: {
      candidateId: "c4",
      displayName: "GO Term",
      basis: "GO:0044217 other organism part",
      recovered: 42,
      admitted: 0,
    },
  });

  it("draws the searches it has measured under the row while it runs", () => {
    renderCard([measured], { started: SEPARATION });

    expect(screen.getByTestId("separation-sketch")).toHaveTextContent(
      "GO Term: GO:0044217 other organism part - 42 positives, 0 negatives",
    );
  });

  it("draws no sketch once the run is done, because the result card shows the tree", () => {
    renderCard([measured, completedPart({ taskId: "t1", status: "success" })], {
      started: SEPARATION,
    });

    expect(screen.getByTestId("data-task-completed")).toHaveTextContent(
      "Separate the controls",
    );
    expect(screen.queryAllByTestId("separation-sketch")).toHaveLength(0);
  });

  it("draws no sketch for any other task", () => {
    renderCard([measured]);

    expect(screen.getByTestId("data-background-task-started")).toHaveTextContent(
      "Run control tests",
    );
    expect(screen.queryAllByTestId("separation-sketch")).toHaveLength(0);
  });
});

describe("durable comparison task pairs its output figure underneath its row", () => {
  it("renders the matching volcano plot beneath its completed task row", () => {
    const compareStarted: BackgroundTaskStarted = {
      taskId: "t1",
      toolName: "run_study_comparison",
      estimatedDurationSeconds: 120,
      label: "Differential expression: A vs B",
    };
    renderCard(
      [
        completedPart({ taskId: "t1", status: "success" }),
        {
          type: "data-eda.viz",
          data: { ...EDA_VOLCANO_VIZ_FIXTURE, taskId: "t1" },
        },
        {
          type: "data-eda.viz",
          data: { ...EDA_VOLCANO_VIZ_FIXTURE, taskId: "t2", effectSizeLabel: "Other" },
        },
      ],
      { started: compareStarted },
    );

    const completed = screen.getByTestId("data-task-completed");
    expect(within(completed).getByTestId("data-eda-viz")).toBeInTheDocument();
    expect(within(completed).getByTestId("figure-caption")).toHaveTextContent(
      "Figure 1.",
    );
    expect(screen.queryAllByTestId("data-eda-viz")).toHaveLength(1);
  });
});
