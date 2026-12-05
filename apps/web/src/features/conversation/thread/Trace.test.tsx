/**
 * @vitest-environment jsdom
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { UIMessage } from "ai";
import type { MessagePart } from "@veupathdb/assistant-client";
import type { SiteResponse, WorkLine } from "@strategist/shared";

import { sitesOptions } from "@/lib/api/sites";
import { DEFAULT_MODEL } from "@/lib/models/__fixtures__/models";
import { useSettingsStore } from "@/state/useSettingsStore";

import { RUN, SAMPLE_RUN } from "../__fixtures__/auditReads";
import { ChatHelpersProvider, type ChatHelpers } from "../runtime/chatHelpersContext";
import { TraceUnderReply } from "./Trace";

vi.mock("@assistant-ui/react", () => ({
  useAuiState: (select: (s: { message: { id: string } }) => unknown) =>
    select({ message: { id: "m1" } }),
}));

vi.mock("sonner", () => ({
  toast: { error: vi.fn(), success: vi.fn(), message: vi.fn() },
  Toaster: () => null,
}));

const SEARCHED: WorkLine = {
  action: "Searched PlasmoDB: Genes with a signal peptide",
  result: "479 genes",
  reason: "to find secreted candidates",
  status: "ok",
  lookups: "looked up 4 searches",
  callIds: ["call_find", "call_count"],
};

const BUILT: WorkLine = {
  action: "Built the strategy",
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

const USAGE: MessagePart = {
  type: "data-lead-usage",
  id: "lu_1",
  data: { modelId: DEFAULT_MODEL.id, tokens: 41800, costUsd: "0.0131" },
};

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

const PARTS: MessagePart[] = [
  tool("search_for_searches", "call_find"),
  tool("count_search", "call_count"),
  tool("build_strategy", "call_build"),
  work([SEARCHED, BUILT]),
  USAGE,
];

function show(
  messages: UIMessage[],
  flags: { raw?: boolean; usage?: boolean } = {},
  status: ChatHelpers["status"] = "ready",
) {
  useSettingsStore.setState({
    showRawToolCalls: flags.raw ?? false,
    showTokenUsage: flags.usage ?? false,
  });
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: Infinity } },
  });
  client.setQueryData(sitesOptions().queryKey, [] as SiteResponse[]);
  return render(
    <QueryClientProvider client={client}>
      <ChatHelpersProvider value={chatOf(messages, status)}>
        <TraceUnderReply />
      </ChatHelpersProvider>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  useSettingsStore.setState({ showRawToolCalls: false, showTokenUsage: false });
});

describe("a turn's work", () => {
  it("collapses to its first action and how many steps follow", () => {
    show([turn(PARTS)]);

    expect(screen.getByTestId("turn-trace-summary")).toHaveTextContent(
      "Searched PlasmoDB: Genes with a signal peptide, to find secreted candidates and 1 more step",
    );
    expect(screen.queryAllByTestId("work-line")).toHaveLength(0);
  });

  it("opens into its action lines, each with the lookups folded into it", async () => {
    show([turn(PARTS)]);

    await userEvent.click(screen.getByTestId("turn-trace-toggle"));

    expect(
      screen.getAllByTestId("work-line-text").map((node) => node.textContent),
    ).toEqual(["Searched PlasmoDB: Genes with a signal peptide", "Built the strategy"]);
    expect(
      screen.getAllByTestId("work-line-reason").map((node) => node.textContent),
    ).toEqual(["to find secreted candidates"]);
    expect(
      screen.getAllByTestId("work-line-result").map((node) => node.textContent),
    ).toEqual(["479 genes"]);
    expect(screen.getByTestId("work-line-lookups")).toHaveTextContent(
      "looked up 4 searches",
    );
  });

  it("shows no tool call and no JSON while raw tool calls are off", async () => {
    const view = show([turn(PARTS)]);

    await userEvent.click(screen.getByTestId("turn-trace-toggle"));

    expect(screen.queryAllByRole("button", { name: "Tool calls" })).toHaveLength(0);
    expect(screen.queryAllByTestId("trace-row")).toHaveLength(0);
    expect(view.container.textContent).not.toContain("wdkStepId");
  });

  it("opens a line into its own tool calls when raw tool calls are on", async () => {
    show([turn(PARTS)], { raw: true });
    await userEvent.click(screen.getByTestId("turn-trace-toggle"));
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

  it("keeps the later line of a call a resumed run settled", async () => {
    const waiting: WorkLine = { ...BUILT, action: "Removed a step", status: "waiting" };
    const settled: WorkLine = { ...BUILT, action: "Removed step 2", status: "ok" };
    show([turn([work([waiting]), work([settled], "w2")])]);

    expect(screen.getByTestId("turn-trace-summary")).toHaveTextContent(
      "Removed step 2",
    );
  });

  it("shows a line the ended turn left running as stopped", async () => {
    show([turn([work([{ ...BUILT, status: "running" }])])]);

    await userEvent.click(screen.getByTestId("turn-trace-toggle"));

    expect(screen.getByTestId("work-line-status")).toHaveAttribute(
      "data-status",
      "stopped",
    );
  });

  it("keeps a line running while its background task runs after the turn", async () => {
    const testing: WorkLine = {
      ...BUILT,
      action: "Testing a step on controls",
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
    show([
      turn([
        tool("run_control_tests_on_step", "call_controls", {
          state: "input-available",
        }),
        started,
        work([testing]),
      ]),
    ]);

    await userEvent.click(screen.getByTestId("turn-trace-toggle"));

    expect(screen.getByTestId("work-line-status")).toHaveAttribute(
      "data-status",
      "running",
    );
  });

  it("shows a line the researcher declined with a glyph of its own", async () => {
    show([
      turn([
        work([
          { ...BUILT, action: "Remove a step", result: "Declined", status: "declined" },
        ]),
      ]),
    ]);

    await userEvent.click(screen.getByTestId("turn-trace-toggle"));

    const glyph = screen.getByTestId("work-line-status");
    expect([glyph.getAttribute("data-status"), glyph.getAttribute("class")]).toEqual([
      "declined",
      "lucide lucide-ban size-3 shrink-0 text-muted-foreground",
    ]);
    expect(
      [
        screen.getByTestId("work-line-text"),
        screen.getByTestId("work-line-result"),
      ].map((node) => node.textContent),
    ).toEqual(["Remove a step", "Declined"]);
  });

  it("shows a line of the live turn as running", async () => {
    show([turn([work([{ ...BUILT, status: "running" }])])], {}, "streaming");

    await userEvent.click(screen.getByTestId("turn-trace-toggle"));

    expect(screen.getByTestId("work-line-status")).toHaveAttribute(
      "data-status",
      "running",
    );
  });

  it("draws nothing for a turn that called no tool", () => {
    const view = show([turn([{ type: "text", text: "Hello." } as MessagePart])]);

    expect(view.container).toBeEmptyDOMElement();
  });

  it("prints the turn's model and totals on the summary row when the switch is on", () => {
    show([turn(PARTS)], { usage: true });

    expect(screen.getByTestId("trace-usage")).toHaveTextContent(
      `${DEFAULT_MODEL.modelName} - 41.8K, $0.01`,
    );
  });

  it("prints no usage line while the switch is off", () => {
    show([turn(PARTS)]);

    expect(screen.queryAllByTestId("trace-usage")).toHaveLength(0);
  });

  it("links a line that read an audit run to its report", async () => {
    const audit = tool("read_audit_run", "call_audit", {
      input: { run_id: RUN },
      output: { answer: SAMPLE_RUN },
    });
    show([
      turn([
        audit,
        work([{ ...BUILT, action: "Read the audit run", callIds: ["call_audit"] }]),
      ]),
    ]);

    await userEvent.click(screen.getByTestId("turn-trace-toggle"));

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
    show([turn([found, work([{ ...SEARCHED, callIds: ["call_find"] }])])]);
    await userEvent.click(screen.getByTestId("turn-trace-toggle"));

    await userEvent.click(screen.getByRole("button", { name: "Related experiments" }));

    expect(screen.getByTestId("trace-row-other-sites")).toHaveTextContent(
      "Oocyst stress",
    );
  });
});
