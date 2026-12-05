/**
 * @vitest-environment jsdom
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { UIMessage } from "ai";
import type { MessagePart } from "@veupathdb/assistant-client";
import type { SiteResponse, WorkLine } from "@strategist/shared";

import { sitesOptions } from "@/lib/api/sites";
import { useSettingsStore } from "@/state/useSettingsStore";

import { RUN, SAMPLE_RUN } from "../__fixtures__/auditReads";
import { ChatHelpersProvider, type ChatHelpers } from "../runtime/chatHelpersContext";
import { WorkGroup } from "./Trace";

vi.mock("@assistant-ui/react", () => ({
  useAuiState: (select: (s: { message: { id: string } }) => unknown) =>
    select({ message: { id: "m1" } }),
}));

vi.mock("sonner", () => ({
  toast: { error: vi.fn(), success: vi.fn(), message: vi.fn() },
  Toaster: () => null,
}));

const SEARCHED: WorkLine = {
  facts: "Searched PlasmoDB: Genes with a signal peptide, 479 genes",
  reason: "to find secreted candidates",
  status: "ok",
  lookups: "looked up 4 searches",
  callIds: ["call_find", "call_count"],
};

const BUILT: WorkLine = {
  facts: "Built the strategy",
  reason: "",
  status: "ok",
  lookups: "",
  callIds: ["call_build"],
};

function tool(name: string, toolCallId: string, extra: object = {}): MessagePart {
  return {
    type: `tool-${name}`,
    toolCallId,
    state: "output-available",
    input: { wdkStepId: 7 },
    output: { estimatedSize: 479 },
    ...extra,
  };
}

function work(lines: WorkLine[], id = "w1"): MessagePart {
  return { type: "data-work-lines", id, data: { lines } };
}

function chatOf(
  messages: UIMessage[],
  status: ChatHelpers["status"] = "ready",
): ChatHelpers {
  return {
    id: "conv-1",
    messages,
    status,
    error: undefined,
    setMessages: () => {},
    sendMessage: async () => {},
    regenerate: async () => {},
    stop: async () => {},
    addToolResult: async () => {},
    addToolOutput: async () => {},
    addToolApprovalResponse: () => {},
    clearError: () => {},
  };
}

function turn(parts: MessagePart[]): UIMessage {
  return { id: "m1", role: "assistant", parts };
}

const CALLS: MessagePart[] = [
  tool("search_for_searches", "call_find"),
  tool("count_search", "call_count"),
  tool("build_strategy", "call_build"),
];

function show(
  lines: WorkLine[],
  calls: MessagePart[] = CALLS,
  flags: { raw?: boolean } = {},
  status: ChatHelpers["status"] = "ready",
) {
  useSettingsStore.setState({ showRawToolCalls: flags.raw ?? false });
  const messages = [turn([...calls, work(lines)])];
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: Infinity } },
  });
  client.setQueryData(sitesOptions().queryKey, [] as SiteResponse[]);
  return render(
    <QueryClientProvider client={client}>
      <ChatHelpersProvider value={chatOf(messages, status)}>
        <WorkGroup data={{ lines }} />
      </ChatHelpersProvider>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  useSettingsStore.setState({ showRawToolCalls: false, showTokenUsage: false });
});

afterEach(() => {
  vi.useRealTimers();
});

function statusOf(): string | null {
  return screen.getByTestId("work-line-status").getAttribute("data-status");
}

describe("a group of a turn's work", () => {
  it("lists every line of its group, with no fold over the turn", () => {
    show([SEARCHED, BUILT]);

    expect(
      screen.getAllByTestId("work-line-text").map((node) => node.textContent),
    ).toEqual([
      "Searched PlasmoDB: Genes with a signal peptide, 479 genes, to find secreted candidates",
      "Built the strategy",
    ]);
    expect(screen.getByTestId("work-group")).not.toHaveTextContent(/more step/);
  });

  it("tucks the lookups of a line under it on a result line", () => {
    show([SEARCHED, BUILT]);

    expect(
      screen.getAllByTestId("work-line-result").map((node) => node.textContent),
    ).toEqual(["⎿ looked up 4 searches"]);
  });

  it("marks each line with a dot", () => {
    show([SEARCHED, BUILT]);

    expect(
      screen.getAllByTestId("work-line-status").map((node) => node.textContent),
    ).toEqual(["●", "●"]);
  });

  it("shows no tool call and no JSON while raw tool calls are off", () => {
    const view = show([SEARCHED, BUILT]);

    expect(screen.queryAllByRole("button", { name: "Tool calls" })).toHaveLength(0);
    expect(screen.queryAllByTestId("trace-row")).toHaveLength(0);
    expect(view.container.textContent).not.toContain("wdkStepId");
  });

  it("opens a line into its own tool calls when raw tool calls are on", async () => {
    show([SEARCHED, BUILT], CALLS, { raw: true });
    const [first] = screen.getAllByTestId("work-line");

    await userEvent.click(
      within(first ?? document.body).getByRole("button", { name: "Tool calls" }),
    );

    const calls = within(first ?? document.body).getAllByTestId("trace-row");
    expect(calls.map((node) => node.textContent)).toEqual([
      "Find searches",
      "Count a search",
    ]);
    expect(
      within(first ?? document.body).getAllByTestId("trace-row-raw")[0],
    ).toHaveTextContent("wdkStepId");
  });

  it("hints how many calls a folded line opens to when raw tool calls are on", () => {
    show([SEARCHED, BUILT], CALLS, { raw: true });

    expect(
      screen
        .getAllByRole("button", { name: "Tool calls" })
        .map((node) => node.textContent),
    ).toEqual(["2 calls", "1 call"]);
  });

  it("shows a line the ended turn left running as stopped", () => {
    show([{ ...BUILT, status: "running" }]);

    expect(statusOf()).toBe("stopped");
  });

  it("keeps a line running while its background task runs after the turn", () => {
    const testing: WorkLine = {
      ...BUILT,
      facts: "Testing a step on controls",
      status: "running",
      callIds: ["call_controls"],
    };
    const started: MessagePart = {
      type: "data-background-task-started",
      data: {
        taskId: "t1",
        toolName: "run_control_tests_on_step",
        estimatedDurationSeconds: 60,
      },
    };
    show(
      [testing],
      [
        tool("run_control_tests_on_step", "call_controls", {
          state: "input-available",
        }),
        started,
      ],
    );

    expect(statusOf()).toBe("running");
    expect(screen.getByTestId("work-line-elapsed")).toBeInTheDocument();
  });

  it("colors a line the researcher declined by its state", () => {
    show([{ ...BUILT, facts: "Declined: removed a step", status: "declined" }]);

    const mark = screen.getByTestId("work-line-status");
    expect([mark.getAttribute("data-status"), mark.className]).toEqual([
      "declined",
      expect.stringContaining("text-warning"),
    ]);
    expect(screen.getByTestId("work-line-text").className).toContain("text-warning");
  });

  it("colors a line that did not finish by its state", () => {
    show([{ ...BUILT, facts: "Did not finish: built the strategy", status: "failed" }]);

    const mark = screen.getByTestId("work-line-status");
    expect([mark.getAttribute("data-status"), mark.className]).toEqual([
      "failed",
      expect.stringContaining("text-destructive"),
    ]);
    expect(screen.getByTestId("work-line-text").className).toContain(
      "text-destructive",
    );
  });

  it("shows a running line of the live turn with a moving mark and its elapsed time", () => {
    vi.useFakeTimers({ toFake: ["Date", "setInterval", "clearInterval"] });
    show(
      [{ ...BUILT, facts: "Searching PlasmoDB", status: "running" }],
      CALLS,
      {},
      "streaming",
    );

    act(() => {
      vi.advanceTimersByTime(4000);
    });

    const mark = screen.getByTestId("work-line-status");
    expect([mark.getAttribute("data-status"), mark.className]).toEqual([
      "running",
      expect.stringContaining("animate-pulse"),
    ]);
    expect(screen.getByTestId("work-line-text")).toHaveTextContent(
      "Searching PlasmoDB",
    );
    expect(screen.getByTestId("work-line-elapsed")).toHaveTextContent("4s");
  });

  it("shows no elapsed time on a line that settled", () => {
    show([BUILT], CALLS, {}, "streaming");

    expect(screen.queryAllByTestId("work-line-elapsed")).toHaveLength(0);
  });

  it("draws nothing for a group with no line", () => {
    const view = show([]);

    expect(view.container).toBeEmptyDOMElement();
  });

  it("links a line that read an audit run to its report", () => {
    const audit = tool("read_audit_run", "call_audit", {
      input: { run_id: RUN },
      output: { answer: SAMPLE_RUN },
    });
    show([{ ...BUILT, facts: "Read the audit run", callIds: ["call_audit"] }], [audit]);

    expect(screen.getByRole("link", { name: "Open the audit report" })).toHaveAttribute(
      "href",
      `/audits/${RUN}`,
    );
  });

  it("opens the related experiments of other sites under a line", async () => {
    const found = tool("search_for_searches", "call_find", {
      output: [
        {
          otherSites: {
            experiments: [
              { site: "cryptodb", datasetId: "DS_9f8e7d", line: "Oocyst stress" },
            ],
          },
        },
      ],
    });
    show([{ ...SEARCHED, callIds: ["call_find"] }], [found]);

    await userEvent.click(screen.getByRole("button", { name: "Related experiments" }));

    expect(screen.getByTestId("trace-row-other-sites")).toHaveTextContent(
      "Oocyst stress",
    );
  });
});
