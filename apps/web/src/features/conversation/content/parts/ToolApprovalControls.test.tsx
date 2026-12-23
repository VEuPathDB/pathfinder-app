/**
 * @vitest-environment jsdom
 */
import type { AuditStartCard } from "@strategist/shared/generated/types/AuditStartCard";
import type { UIMessage } from "ai";
import { describe, it, expect, beforeEach, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { toast } from "sonner";

import { useSettingsStore } from "@/state/useSettingsStore";

import {
  ChatHelpersProvider,
  type ChatHelpers,
} from "../../runtime/chatHelpersContext";
import {
  ToolApprovalCard,
  ToolApprovalControls,
  findToolApproval,
} from "./ToolApprovalControls";

vi.mock("sonner", () => ({ toast: { error: vi.fn() } }));

const recordProductEvent = vi.hoisted(() => vi.fn());

vi.mock("@/lib/api/productEvents", () => ({ recordProductEvent }));

beforeEach(() => {
  vi.mocked(toast.error).mockClear();
  recordProductEvent.mockClear();
  useSettingsStore.setState({ showRawToolCalls: false, showTokenUsage: true });
});

function assistantMessage(parts: UIMessage["parts"]): UIMessage {
  return { id: "m1", role: "assistant", parts };
}

function pendingPart(toolType: `tool-${string}`): UIMessage["parts"][number] {
  return {
    type: toolType,
    toolCallId: "call-1",
    state: "approval-requested",
    input: { stepId: "step-7" },
    approval: { id: "appr-1" },
  };
}

function makeChat(
  messages: UIMessage[],
  addToolApprovalResponse: ChatHelpers["addToolApprovalResponse"],
): ChatHelpers {
  return {
    id: "conv-1",
    messages,
    status: "ready",
    error: undefined,
    setMessages: () => {},
    sendMessage: async () => {},
    regenerate: async () => {},
    stop: async () => {},
    addToolResult: async () => {},
    addToolOutput: async () => {},
    addToolApprovalResponse,
    clearError: () => {},
  };
}

function renderControls(
  parts: UIMessage["parts"],
  respond: ChatHelpers["addToolApprovalResponse"] = () => {},
) {
  const chat = makeChat([assistantMessage(parts)], respond);
  return render(
    <ChatHelpersProvider value={chat}>
      <ToolApprovalCard toolCallId="call-1" />
    </ChatHelpersProvider>,
  );
}

function renderInThread(
  parts: UIMessage["parts"],
  status: ChatHelpers["status"] = "ready",
) {
  const chat = { ...makeChat([assistantMessage(parts)], () => {}), status };
  return render(
    <ChatHelpersProvider value={chat}>
      <ToolApprovalControls toolCallId="call-1" />
    </ChatHelpersProvider>,
  );
}

function respondedPart(toolType: `tool-${string}`): UIMessage["parts"][number] {
  return {
    type: toolType,
    toolCallId: "call-1",
    state: "approval-responded",
    input: {},
    approval: { id: "appr-1", approved: false },
  };
}

describe("findToolApproval", () => {
  it("reads the approval id, tool name and input off a pending approval part", () => {
    const view = findToolApproval(
      [assistantMessage([pendingPart("tool-delete_step")])],
      "call-1",
    );
    expect(view).not.toBeNull();
    expect(view?.approvalId).toBe("appr-1");
    expect(view?.toolName).toBe("delete_step");
    expect(view?.decision).toBe("pending");
    expect(view?.input).toEqual({ stepId: "step-7" });
  });

  it("reports approved once the SDK marks the part approval-responded", () => {
    const view = findToolApproval(
      [
        assistantMessage([
          {
            type: "tool-clear_strategy",
            toolCallId: "call-1",
            state: "approval-responded",
            input: {},
            approval: { id: "appr-1", approved: true },
          },
        ]),
      ],
      "call-1",
    );
    expect(view?.decision).toBe("approved");
  });

  it("reports denied for a denied response and for a denied output", () => {
    const responded = findToolApproval(
      [
        assistantMessage([
          {
            type: "tool-clear_strategy",
            toolCallId: "call-1",
            state: "approval-responded",
            input: {},
            approval: { id: "appr-1", approved: false },
          },
        ]),
      ],
      "call-1",
    );
    expect(responded?.decision).toBe("denied");

    const output = findToolApproval(
      [
        assistantMessage([
          {
            type: "tool-clear_strategy",
            toolCallId: "call-1",
            state: "output-denied",
            input: {},
            approval: { id: "appr-1", approved: false },
          },
        ]),
      ],
      "call-1",
    );
    expect(output?.decision).toBe("denied");
  });

  it("reports answered for a card the researcher answered by typing", () => {
    const typed: UIMessage = {
      id: "u2",
      role: "user",
      parts: [{ type: "text", text: "No, keep that step." }],
    };
    const view = findToolApproval(
      [assistantMessage([pendingPart("tool-delete_step")]), typed],
      "call-1",
    );
    expect(view?.decision).toBe("answered");
  });

  it("offers no buttons on a card the researcher answered by typing", () => {
    const typed: UIMessage = {
      id: "u2",
      role: "user",
      parts: [{ type: "text", text: "No, keep that step." }],
    };
    const chat = makeChat(
      [assistantMessage([pendingPart("tool-delete_step")]), typed],
      () => {},
    );
    render(
      <ChatHelpersProvider value={chat}>
        <ToolApprovalControls toolCallId="call-1" />
      </ChatHelpersProvider>,
    );

    expect(screen.getByTestId("tool-approval-decision")).toHaveTextContent(
      "Answered in your next message",
    );
    expect(screen.queryByTestId("tool-approval-approve")).toBeNull();
  });

  it("asks the latest question a call wrote when it asked again", () => {
    const first = "Replace the current strategy (3 steps, 410 genes) with a new one?";
    const moved = "Replace the current strategy (3 steps, 95 genes) with a new one?";
    const summary = (text: string): UIMessage["parts"][number] => ({
      type: "data-tool-summary",
      data: { toolCallId: "call-1", action: text },
    });
    const view = findToolApproval(
      [
        assistantMessage([
          pendingPart("tool-build_strategy"),
          summary(first),
          summary(moved),
        ]),
      ],
      "call-1",
    );
    expect(view?.asked).toBe(moved);
  });

  it("shows the question its last answer was given to once the call is decided", () => {
    const first = "Replace the current strategy (3 steps, 410 genes) with a new one?";
    const moved = "Replace the current strategy (3 steps, 95 genes) with a new one?";
    const summary = (text: string): UIMessage["parts"][number] => ({
      type: "data-tool-summary",
      data: { toolCallId: "call-1", action: text },
    });
    const answer = (approvalId: string): UIMessage["parts"][number] => ({
      type: "data-tool-approval",
      data: { toolCallId: "call-1", approvalId, approved: true },
    });
    const view = findToolApproval(
      [
        assistantMessage([
          {
            type: "tool-build_strategy",
            toolCallId: "call-1",
            state: "output-available",
            input: {},
            output: {},
            approval: { id: "appr-2", approved: true },
          },
          summary(first),
          answer("appr-1"),
          summary(moved),
          answer("appr-2"),
          summary("1 step, 800 genes"),
        ]),
      ],
      "call-1",
    );
    expect(view?.asked).toBe(moved);
  });

  it("reads recorded approval even while the tool part is still approval-requested", () => {
    const approvedView = findToolApproval(
      [
        assistantMessage([
          pendingPart("tool-build_strategy"),
          {
            type: "data-tool-approval",
            data: { toolCallId: "call-1", approvalId: "appr-1", approved: true },
          },
        ]),
      ],
      "call-1",
    );
    const deniedView = findToolApproval(
      [
        assistantMessage([
          pendingPart("tool-build_strategy"),
          {
            type: "data-tool-approval",
            data: { toolCallId: "call-1", approvalId: "appr-1", approved: false },
          },
        ]),
      ],
      "call-1",
    );
    expect(approvedView?.decision).toBe("approved");
    expect(deniedView?.decision).toBe("denied");
  });

  it("reads a question with its result as one line", () => {
    const view = findToolApproval(
      [
        assistantMessage([
          pendingPart("tool-start_gene_model_audit"),
          {
            type: "data-tool-summary",
            data: {
              toolCallId: "call-1",
              action: "Planned a gene-model audit",
              result: "1 genome, about 2 hours",
            },
          },
        ]),
      ],
      "call-1",
    );
    expect(view?.asked).toBe("Planned a gene-model audit, 1 genome, about 2 hours");
  });

  it("ignores tool parts that carry no approval and unmatched call ids", () => {
    const parts: UIMessage["parts"] = [
      {
        type: "tool-get_strategy",
        toolCallId: "call-1",
        state: "input-available",
        input: {},
      },
    ];
    expect(findToolApproval([assistantMessage(parts)], "call-1")).toBe(null);
    expect(
      findToolApproval([assistantMessage([pendingPart("tool-delete_step")])], "call-2"),
    ).toBe(null);
  });
});

const ASKED = "Delete step 'Transform by Orthology' (GenesByOrthologs, 142 genes)?";

const AUDIT_START: AuditStartCard = {
  toolCallId: "call-1",
  siteId: "exampledb",
  genomes: ["Examplea alpha A"],
  comparison: [],
  referenceGenome: null,
  checks: ["gene_length"],
  checkTitles: ["Gene length against orthologs"],
  targets: 0,
  leftOut: [],
  refusedTargets: [],
  wdkRequests: 240,
  storeReads: 12,
  hours: 1.5,
  hoursAtMost: 6,
  modelReviews: 50,
};

function summaryPart(summary: string): UIMessage["parts"][number] {
  return {
    type: "data-tool-summary",
    data: { toolCallId: "call-1", action: summary, status: "ok" },
  };
}

describe("ToolApprovalControls", () => {
  it("names the step a delete removes by the line written when it asked", () => {
    renderControls([pendingPart("tool-delete_step"), summaryPart(ASKED)]);
    expect(screen.getByTestId("approval-card-title")).toHaveTextContent(ASKED);
  });

  it("draws the audit start card under its question", () => {
    renderControls([
      pendingPart("tool-start_gene_model_audit"),
      summaryPart("Start this audit?"),
      { type: "data-audit-start", id: "call-1", data: AUDIT_START },
    ]);
    expect(screen.getByTestId("approval-card-title")).toHaveTextContent(
      "Start this audit?",
    );
    expect(screen.getByTestId("approval-card-details")).toHaveTextContent(
      "Genomes: Examplea alpha A",
    );
    expect(screen.getByTestId("approval-card-details")).toHaveTextContent(
      "Up to 50 model reviews",
    );
  });

  it("asks an audit start alone when no start card was drawn", () => {
    renderControls([
      pendingPart("tool-start_gene_model_audit"),
      summaryPart("Start this audit?"),
    ]);
    expect(screen.getByTestId("approval-card-title")).toHaveTextContent(
      "Start this audit?",
    );
    expect(screen.queryByTestId("approval-card-details")).toBeNull();
  });

  it("draws no start card another call drew", () => {
    renderControls([
      pendingPart("tool-start_gene_model_audit"),
      summaryPart("Start this audit?"),
      {
        type: "data-audit-start",
        id: "call-2",
        data: { ...AUDIT_START, toolCallId: "call-2" },
      },
    ]);
    expect(screen.getByTestId("approval-card-title")).toHaveTextContent(
      "Start this audit?",
    );
    expect(screen.queryByTestId("approval-card-details")).toBeNull();
    expect(screen.getByTestId("tool-approval-deny")).toHaveTextContent("Deny");
    expect(screen.getByTestId("tool-approval-approve")).toHaveTextContent("Approve");
  });

  it("keeps the asked line on a replayed card after the step is gone", () => {
    renderControls([
      {
        type: "tool-delete_step",
        toolCallId: "call-1",
        state: "output-available",
        input: { stepId: "c_orthologs_pvivax_p01" },
        output: { ok: true },
        approval: { id: "appr-1", approved: true },
      },
      summaryPart(ASKED),
      summaryPart("Deleted c_orthologs_pvivax_p01, 3 steps left"),
    ]);
    expect(screen.getByTestId("tool-approval-decision")).toHaveTextContent(
      `Approved: ${ASKED}`,
    );
  });

  it("keeps the bespoke question of a tool the api does not name", () => {
    renderControls([
      pendingPart("tool-clear_strategy"),
      summaryPart("Cleared 3 steps"),
    ]);
    expect(screen.getByTestId("approval-card-title")).toHaveTextContent(
      "Clear the strategy? This removes every step from this conversation and from VEuPathDB.",
    );
  });

  it("asks the question in one card that names the tool", () => {
    renderControls([pendingPart("tool-delete_step")]);
    expect(screen.getByTestId("approval-card-title")).toHaveTextContent(
      "Delete step needs your approval before it runs.",
    );
    expect(screen.getByTestId("tool-approval-approve")).toBeInTheDocument();
    expect(screen.getByTestId("tool-approval-deny")).toBeInTheDocument();
  });

  it("names what a deletion removes instead of the standing sentence", () => {
    renderControls([pendingPart("tool-clear_strategy")]);
    expect(screen.getByTestId("approval-card-title")).toHaveTextContent(
      "Clear the strategy? This removes every step from this conversation and from VEuPathDB.",
    );
    expect(screen.getByTestId("approval-card-title")).not.toHaveTextContent(
      "needs your approval before it runs",
    );
  });

  it("keeps the call's input out of the card while the dev flag is off", () => {
    useSettingsStore.setState({ showRawToolCalls: false });
    const { container } = renderControls([pendingPart("tool-delete_step")]);
    expect(screen.getByTestId("approval-card")).toBeInTheDocument();
    expect(container.textContent).not.toContain("step-7");
    expect(container.textContent).not.toContain("stepId");
  });

  it("shows the call's input in the card while the dev flag is on", () => {
    useSettingsStore.setState({ showRawToolCalls: true });
    const { container } = renderControls([pendingPart("tool-delete_step")]);
    expect(container.textContent).toContain("stepId");
    expect(container.textContent).toContain("step-7");
  });

  it("approves with the approval id from the part", () => {
    const respond = vi.fn();
    renderControls([pendingPart("tool-optimize_search_parameters")], respond);
    fireEvent.click(screen.getByTestId("tool-approval-approve"));
    expect(respond).toHaveBeenCalledWith({ id: "appr-1", approved: true });
  });

  it("denies with the approval id from the part", () => {
    const respond = vi.fn();
    renderControls([pendingPart("tool-clear_strategy")], respond);
    fireEvent.click(screen.getByTestId("tool-approval-deny"));
    expect(respond).toHaveBeenCalledWith({ id: "appr-1", approved: false });
  });

  it("records an approval as card_answered with the tool name and conversation", () => {
    renderControls([pendingPart("tool-optimize_search_parameters")]);
    fireEvent.click(screen.getByTestId("tool-approval-approve"));
    expect(recordProductEvent.mock.calls).toEqual([
      [
        {
          event: "card_answered",
          toolName: "optimize_search_parameters",
          approved: true,
          conversationId: "conv-1",
        },
      ],
    ]);
  });

  it("records a denial as card_answered with approved false", () => {
    renderControls([pendingPart("tool-clear_strategy")]);
    fireEvent.click(screen.getByTestId("tool-approval-deny"));
    expect(recordProductEvent.mock.calls).toEqual([
      [
        {
          event: "card_answered",
          toolName: "clear_strategy",
          approved: false,
          conversationId: "conv-1",
        },
      ],
    ]);
  });

  it("reports a rejected approval response through toast.error", async () => {
    const respond = vi.fn(() => Promise.reject(new Error("network down")));
    renderControls([pendingPart("tool-delete_step")], respond);
    fireEvent.click(screen.getByTestId("tool-approval-approve"));
    await waitFor(() => {
      expect(vi.mocked(toast.error)).toHaveBeenCalledWith("Approval could not be sent");
    });
  });
});

describe("ToolApprovalControls in the thread", () => {
  it("renders an open card inline once the turn is settled", () => {
    renderInThread([pendingPart("tool-delete_step")], "ready");
    expect(screen.getByTestId("approval-card")).toBeInTheDocument();
    expect(screen.getByTestId("tool-approval-approve")).toBeInTheDocument();
    expect(screen.getByTestId("tool-approval-deny")).toBeInTheDocument();
  });

  it("hides an open card while the turn is still streaming", () => {
    renderInThread([pendingPart("tool-delete_step")], "streaming");
    expect(screen.queryByTestId("approval-card")).not.toBeInTheDocument();
    expect(screen.queryByTestId("tool-approval-decision")).not.toBeInTheDocument();
  });

  it("renders nothing for consult_user, whose record the consult card draws", () => {
    renderInThread([respondedPart("tool-consult_user")]);
    expect(screen.queryByTestId("tool-approval-decision")).not.toBeInTheDocument();
  });

  it("renders nothing for adopt_separating_strategy, whose record the separation card draws", () => {
    renderInThread([respondedPart("tool-adopt_separating_strategy")]);
    expect(screen.queryByTestId("tool-approval-decision")).not.toBeInTheDocument();
  });

  it("keeps the recorded decision once answered", () => {
    renderInThread([respondedPart("tool-delete_step")]);
    expect(screen.queryByTestId("tool-approval-approve")).not.toBeInTheDocument();
    expect(screen.getByTestId("tool-approval-decision")).toHaveTextContent("Denied");
  });

  it("renders nothing when the tool call carries no approval", () => {
    renderInThread([
      {
        type: "tool-get_strategy",
        toolCallId: "call-1",
        state: "input-available",
        input: {},
      },
    ]);
    expect(screen.queryByTestId("tool-approval-controls")).not.toBeInTheDocument();
  });
});
