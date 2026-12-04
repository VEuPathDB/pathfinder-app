/**
 * @vitest-environment jsdom
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render } from "@testing-library/react";
import type { UIMessage } from "ai";
import { reduceSnapshot, type MessagePart } from "@veupathdb/assistant-client";

import { useSettingsStore } from "@/state/useSettingsStore";

import { ChatHelpersProvider, type ChatHelpers } from "../runtime/chatHelpersContext";
import { TraceAnchor } from "./TraceAnchor";
import recordedTurn from "../__fixtures__/recordedTurn.json";
import { DEFAULT_MODEL } from "@/lib/models/__fixtures__/models";

const current = vi.hoisted(() => ({ messageId: "m1" }));

vi.mock("@assistant-ui/react", () => ({
  useAuiState: (select: (s: { message: { id: string } }) => unknown) =>
    select({ message: { id: current.messageId } }),
}));

beforeEach(() => {
  current.messageId = "m1";
});

vi.mock("sonner", () => ({
  toast: { error: vi.fn(), success: vi.fn(), message: vi.fn() },
  Toaster: () => null,
}));

const ROW_LABELS = [
  "Find studies",
  "Open study",
  "Preview samples",
  "Run control tests",
  "Optimize parameters",
];

function turnParts(): MessagePart[] {
  const assistant = reduceSnapshot(recordedTurn as unknown[]).find(
    (message) => message.role === "assistant",
  );
  if (assistant === undefined) throw new Error("the recorded turn holds no message");
  return assistant.parts;
}

function chatWith(
  parts: MessagePart[],
  status: ChatHelpers["status"] = "ready",
): ChatHelpers {
  const message: UIMessage = { id: "m1", role: "assistant", parts };
  return {
    id: "conv-1",
    messages: [message],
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

function leadUsage(extra: Record<string, unknown> = {}): MessagePart {
  return {
    type: "data-lead-usage",
    id: "lu_1",
    data: {
      modelId: DEFAULT_MODEL.id,
      tokens: 41800,
      costUsd: "0.0131",
      ...extra,
    },
  };
}

/** Two stretches of work with prose between them. */
function twoRuns(usage: MessagePart = leadUsage()): MessagePart[] {
  return [
    {
      type: "tool-search_eda_studies",
      toolCallId: "call_a",
      state: "output-available",
      input: {},
      output: {},
    },
    { type: "text", text: "Here is what I found." },
    {
      type: "tool-update_leaf_params",
      toolCallId: "call_b",
      state: "output-available",
      input: {},
      output: {},
    },
    usage,
  ] as MessagePart[];
}

function anchorFor(toolCallId: string, toolName: string, parts = turnParts()) {
  useSettingsStore.setState({ showRawToolCalls: false, showTokenUsage: true });
  return render(
    <ChatHelpersProvider value={chatWith(parts)}>
      <TraceAnchor
        toolName={toolName}
        toolCallId={toolCallId}
        args={{}}
        result={undefined}
        status={{ type: "complete" }}
      />
    </ChatHelpersProvider>,
  );
}

const TYPED: UIMessage = {
  id: "u2",
  role: "user",
  parts: [{ type: "text", text: "No, keep that step." }],
};

function threadChat(messages: UIMessage[]): ChatHelpers {
  return { ...chatWith([]), messages };
}

describe("a card the researcher answered by typing", () => {
  it("reads its row as stopped and the turn as no longer waiting", () => {
    useSettingsStore.setState({ showRawToolCalls: false, showTokenUsage: true });
    const card: UIMessage = {
      id: "m1",
      role: "assistant",
      parts: [
        {
          type: "tool-delete_step",
          toolCallId: "call_delete",
          state: "approval-requested",
          input: { step_id: "s2" },
          approval: { id: "call_delete" },
        },
      ],
    };
    const view = render(
      <ChatHelpersProvider value={threadChat([card, TYPED])}>
        <TraceAnchor
          toolName="delete_step"
          toolCallId="call_delete"
          args={{}}
          result={undefined}
          status={{ type: "requires-action" }}
        />
      </ChatHelpersProvider>,
    );

    expect(view.getByTestId("turn-trace-summary")).toHaveTextContent("1 step");
    expect(view.queryByTestId("approval-card")).toBeNull();
    expect(view.getByTestId("tool-approval-decision")).toHaveTextContent(
      "Answered in your next message",
    );
  });
});

describe("an anchor whose call id an earlier message also holds", () => {
  it("draws the run of its own message", () => {
    useSettingsStore.setState({ showRawToolCalls: false, showTokenUsage: true });
    const card: UIMessage = {
      id: "m1",
      role: "assistant",
      parts: [
        {
          type: "tool-delete_step",
          toolCallId: "call_9",
          state: "approval-requested",
          input: {},
          approval: { id: "call_9" },
        },
      ],
    };
    const edit: UIMessage = {
      id: "m3",
      role: "assistant",
      parts: [
        {
          type: "tool-update_leaf_params",
          toolCallId: "call_9",
          state: "output-available",
          input: {},
          output: {},
        },
      ],
    };
    current.messageId = "m3";
    const view = render(
      <ChatHelpersProvider value={threadChat([card, TYPED, edit])}>
        <TraceAnchor
          toolName="update_leaf_params"
          toolCallId="call_9"
          args={{}}
          result={undefined}
          status={{ type: "complete" }}
        />
      </ChatHelpersProvider>,
    );

    expect(view.getByTestId("turn-trace")).toHaveTextContent("Update parameters");
  });
});

describe("TraceAnchor", () => {
  it("draws the whole run once, at the run's first row-bearing part", () => {
    const view = anchorFor("call_1", "search_eda_studies");
    expect(view.getAllByTestId("turn-trace")).toHaveLength(1);
    const rows = view.getAllByTestId("trace-row");
    expect(rows).toHaveLength(5);
    expect(rows.map((node) => node.textContent)).toEqual(
      expect.arrayContaining([expect.stringContaining("Find studies")]),
    );
    ROW_LABELS.forEach((label, index) => {
      expect(rows[index]).toHaveTextContent(label);
    });
  });

  it("draws nothing at any later tool call of the same run", () => {
    for (const id of ["call_2", "call_3", "call_4", "call_5"]) {
      const view = anchorFor(id, "open_eda_analysis");
      expect(view.container.innerHTML).toBe("");
      view.unmount();
    }
  });

  it("leaves the approval the run is waiting on to the composer dock", () => {
    const view = anchorFor("call_1", "search_eda_studies");
    expect(view.getByTestId("turn-trace-summary")).toBeInTheDocument();
    expect(view.queryByTestId("approval-card")).toBeNull();
  });

  it("prints the turn's model with the whole turn's tokens and cost", () => {
    const view = anchorFor("call_1", "search_eda_studies");
    expect(view.getByTestId("trace-usage")).toHaveTextContent(
      `${DEFAULT_MODEL.modelName} - 41.8K, $0.01`,
    );
  });

  it("prints the turn's usage once, on the last run of the message", () => {
    const first = anchorFor("call_a", "search_eda_studies", twoRuns());
    expect(first.queryAllByTestId("trace-usage")).toHaveLength(0);
    expect(first.getAllByTestId("trace-row")).toHaveLength(1);
    first.unmount();

    const last = anchorFor("call_b", "update_leaf_params", twoRuns());
    expect(last.getByTestId("trace-usage")).toHaveTextContent(
      `${DEFAULT_MODEL.modelName} - 41.8K, $0.01`,
    );
  });

  it("names the reasoning effort the turn ran at beside the model", () => {
    const view = anchorFor(
      "call_b",
      "update_leaf_params",
      twoRuns(leadUsage({ reasoningEffort: "high" })),
    );
    expect(view.getByTestId("trace-usage")).toHaveTextContent(
      `${DEFAULT_MODEL.modelName} (high) - 41.8K, $0.01`,
    );
  });

  it("names no effort for a turn whose effort is none", () => {
    const view = anchorFor(
      "call_b",
      "update_leaf_params",
      twoRuns(leadUsage({ reasoningEffort: "none" })),
    );
    expect(view.getByTestId("trace-usage")).toHaveTextContent(
      `${DEFAULT_MODEL.modelName} - 41.8K, $0.01`,
    );
  });

  it("names no effort for a turn that reports none", () => {
    const view = anchorFor("call_b", "update_leaf_params", twoRuns());
    expect(view.getByTestId("trace-usage")).toHaveTextContent(
      `${DEFAULT_MODEL.modelName} - 41.8K, $0.01`,
    );
  });

  it("prints no usage line when the dev flag is off", () => {
    useSettingsStore.setState({ showRawToolCalls: false, showTokenUsage: false });
    const view = render(
      <ChatHelpersProvider value={chatWith(turnParts())}>
        <TraceAnchor
          toolName="search_eda_studies"
          toolCallId="call_1"
          args={{}}
          result={undefined}
          status={{ type: "complete" }}
        />
      </ChatHelpersProvider>,
    );
    expect(view.queryAllByTestId("trace-usage")).toHaveLength(0);
    expect(view.getAllByTestId("trace-row")).toHaveLength(5);
  });

  it("names no figure, no notice and no task among its rows", () => {
    const view = anchorFor("call_1", "search_eda_studies");
    const text = view.getAllByTestId("trace-row").map((node) => node.textContent);
    expect(text.join(" ")).not.toContain("eda.viz");
    expect(text.join(" ")).not.toContain("turn-failed");
    expect(view.queryAllByTestId("figure")).toHaveLength(0);
    expect(view.queryAllByTestId("task-row")).toHaveLength(0);
  });

  it("puts no call JSON in the thread while the dev flag is off", () => {
    const view = anchorFor("call_1", "search_eda_studies");
    expect(view.container.textContent).not.toContain("wdkStepId");
    expect(view.container.textContent).not.toContain("datasetId");
  });

  it("draws no row for a summary the wire's schema refuses", () => {
    // A summary the wire's schema refuses: the field is not a string.
    const malformed = {
      type: "tool-update_leaf_params",
      toolCallId: "call_x",
      state: "output-available",
      input: {},
      output: { ok: true },
      summary: 42,
    } as unknown as MessagePart;
    const parts: MessagePart[] = [malformed];
    const view = render(
      <ChatHelpersProvider value={chatWith(parts)}>
        <TraceAnchor
          toolName="update_leaf_params"
          toolCallId="call_x"
          args={{}}
          result={undefined}
          status={{ type: "complete" }}
        />
      </ChatHelpersProvider>,
    );
    expect(view.getAllByTestId("trace-row")).toHaveLength(1);
    expect(view.queryAllByTestId("trace-row-summary")).toHaveLength(0);
  });
});
