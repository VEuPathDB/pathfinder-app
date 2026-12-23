/**
 * @vitest-environment jsdom
 */
import type { UIMessage } from "ai";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import type { SeparationReport } from "@strategist/shared";

import { qaRecording } from "@/lib/testing/qaRecording";
import {
  ChatHelpersProvider,
  type ChatHelpers,
} from "../../runtime/chatHelpersContext";
import { findAdoption } from "./separationCardData";
import { chatHelpersFor, threadPart, type ThreadPart } from "./threadFixture";

let mockIsRunning = false;

vi.mock("@assistant-ui/react", () => ({
  useAuiState: (
    select: (s: { message: { id: string }; thread: { isRunning: boolean } }) => unknown,
  ) => select({ message: { id: "m1" }, thread: { isRunning: mockIsRunning } }),
}));

import { SeparationCard, SeparationCardView } from "./SeparationCard";

const recorded = qaRecording(
  import.meta.url,
  "../../__fixtures__/separationResult.json",
);
const REPORT = (recorded ?? {}) as SeparationReport;
const CALL_ID = "call_adopt_separating_strategy";

const CARD = {
  type: "tool-adopt_separating_strategy",
  toolCallId: CALL_ID,
  input: { task_id: REPORT.taskId },
} as const;

const PENDING: ThreadPart = {
  ...CARD,
  state: "approval-requested",
  approval: { id: "approval-9" },
};

type Response = Parameters<ChatHelpers["addToolApprovalResponse"]>[0];

const REPLACE_QUESTION =
  "Replace the current strategy (3 steps, 120 genes) with a new one?";

function messages(card: ThreadPart, ...more: ThreadPart[]): UIMessage[] {
  return [
    {
      id: "m1",
      role: "assistant",
      parts: [threadPart("data-separation-result", REPORT), card, ...more],
    },
  ];
}

function renderCard(
  card: ThreadPart,
  responses: Response[] = [],
  more: ThreadPart[] = [],
): void {
  render(
    <ChatHelpersProvider
      value={{
        ...chatHelpersFor(messages(card, ...more)),
        addToolApprovalResponse: (response) => {
          responses.push(response);
        },
      }}
    >
      <SeparationCardView messageId="m1" toolCallId={CALL_ID} />
    </ChatHelpersProvider>,
  );
}

beforeEach(() => {
  mockIsRunning = false;
});

afterEach(() => cleanup());

describe.skipIf(recorded === null)("the separation card", () => {
  it("asks the question the run's counts wrote", () => {
    renderCard(PENDING);

    expect(screen.getByTestId("separation-question").textContent).toBe(
      "Build the closest strategy found: 3 searches returning 50 of 80 " +
        "positives and 0 of 40 negatives in 800 genes?",
    );
    expect(screen.getByRole("button", { name: "Yes" })).toBeEnabled();
  });

  it("sends the approval for its own call on a yes", () => {
    const responses: Response[] = [];
    renderCard(PENDING, responses);

    fireEvent.click(screen.getByRole("button", { name: "Yes" }));

    expect(responses).toEqual([{ id: "approval-9", approved: true }]);
  });

  it("sends a no with the note as its reason", () => {
    const responses: Response[] = [];
    renderCard(PENDING, responses);
    fireEvent.change(screen.getByRole("textbox", { name: "Why not" }), {
      target: { value: "Keep the strategy I have." },
    });

    fireEvent.click(screen.getByRole("button", { name: "No" }));

    expect(responses).toEqual([
      { id: "approval-9", approved: false, reason: "Keep the strategy I have." },
    ]);
  });

  it("shows the answer once the card is declined", () => {
    renderCard({
      ...CARD,
      state: "output-denied",
      approval: { id: "approval-9", approved: false },
    });

    expect(screen.getByTestId("separation-decision").textContent).toBe("You said no.");
    expect(screen.queryByRole("button", { name: "Yes" })).toBeNull();
  });

  it("offers no answer on a card the researcher answered by typing", () => {
    const typed: UIMessage = {
      id: "u2",
      role: "user",
      parts: [{ type: "text", text: "Keep the strategy I have." }],
    };
    render(
      <ChatHelpersProvider value={chatHelpersFor([...messages(PENDING), typed])}>
        <SeparationCard toolCallId={CALL_ID} />
      </ChatHelpersProvider>,
    );

    expect(screen.getByTestId("separation-decision").textContent).toBe(
      "You answered in your next message.",
    );
    expect(screen.queryByRole("button", { name: "Yes" })).toBeNull();
  });

  it("renders an open card inline when the turn is settled", () => {
    render(
      <ChatHelpersProvider value={chatHelpersFor(messages(PENDING))}>
        <SeparationCard toolCallId={CALL_ID} />
      </ChatHelpersProvider>,
    );

    expect(screen.getByTestId("separation-question")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Yes" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "No" })).toBeEnabled();
  });

  it("hides an open card while the turn is still running", () => {
    mockIsRunning = true;
    const { container } = render(
      <ChatHelpersProvider value={chatHelpersFor(messages(PENDING))}>
        <SeparationCard toolCallId={CALL_ID} />
      </ChatHelpersProvider>,
    );

    expect(container.innerHTML).toBe("");
  });

  it("asks the replace question the api wrote when the build replaces a strategy", () => {
    renderCard(
      PENDING,
      [],
      [
        threadPart("data-tool-summary", {
          toolCallId: CALL_ID,
          action: REPLACE_QUESTION,
        }),
      ],
    );

    expect(screen.getByTestId("separation-question").textContent).toBe(
      REPLACE_QUESTION,
    );
  });

  it("asks the latest replace question when the strategy moved since the first", () => {
    const moved = "Replace the current strategy (3 steps, 95 genes) with a new one?";
    renderCard(
      PENDING,
      [],
      [
        threadPart("data-tool-summary", {
          toolCallId: CALL_ID,
          action: REPLACE_QUESTION,
        }),
        threadPart("data-tool-summary", { toolCallId: CALL_ID, action: moved }),
      ],
    );

    expect(screen.getByTestId("separation-question").textContent).toBe(moved);
  });

  it("keeps the replace question once the researcher said yes to it", () => {
    renderCard(
      {
        ...CARD,
        state: "output-available",
        output: {},
        approval: { id: "approval-9", approved: true },
      },
      [],
      [
        threadPart("data-tool-summary", {
          toolCallId: CALL_ID,
          action: REPLACE_QUESTION,
        }),
        threadPart("data-tool-summary", {
          toolCallId: CALL_ID,
          action: "Built the strategy",
          result: "1 step, 800 genes",
        }),
      ],
    );

    expect([
      screen.getByTestId("separation-question").textContent,
      screen.getByTestId("separation-decision").textContent,
    ]).toEqual([REPLACE_QUESTION, "You said yes."]);
  });

  it("keeps the question the last yes was given to after the strategy moved", () => {
    const moved = "Replace the current strategy (3 steps, 95 genes) with a new one?";
    const summary = (text: string): ThreadPart =>
      threadPart("data-tool-summary", { toolCallId: CALL_ID, action: text });
    const answer = (approvalId: string): ThreadPart =>
      threadPart("data-tool-approval", {
        toolCallId: CALL_ID,
        approvalId,
        approved: true,
      });
    renderCard(
      {
        ...CARD,
        state: "output-available",
        output: {},
        approval: { id: "approval-10", approved: true },
      },
      [],
      [
        summary(REPLACE_QUESTION),
        answer("approval-9"),
        summary(moved),
        answer("approval-10"),
        summary("1 step, 800 genes"),
      ],
    );

    expect([
      screen.getByTestId("separation-question").textContent,
      screen.getByTestId("separation-decision").textContent,
    ]).toEqual([moved, "You said yes."]);
  });

  it("says the build ran unasked when no question was put to the researcher", () => {
    renderCard(
      { ...CARD, state: "output-available", output: {} },
      [],
      [
        threadPart("data-tool-summary", {
          toolCallId: CALL_ID,
          action: "Built the strategy",
          result: "1 step, 800 genes",
        }),
      ],
    );

    expect(screen.getByTestId("separation-decision").textContent).toBe(
      "Built at once: no strategy was replaced, so nothing was asked.",
    );
  });

  it("reads the answer a replayed thread recorded beside the call", () => {
    renderCard(
      { ...CARD, state: "output-available", output: {} },
      [],
      [
        threadPart("data-tool-approval", {
          toolCallId: CALL_ID,
          approvalId: "approval-9",
          approved: true,
        }),
      ],
    );

    expect(screen.getByTestId("separation-decision").textContent).toBe("You said yes.");
  });

  it("reads the recorded approval while the tool part is still approval-requested", () => {
    renderCard(
      PENDING,
      [],
      [
        threadPart("data-tool-approval", {
          toolCallId: CALL_ID,
          approvalId: "approval-9",
          approved: false,
        }),
      ],
    );

    expect(screen.getByTestId("separation-decision").textContent).toBe("You said no.");
  });

  it("reads no card when no result carries the task", () => {
    const other: ThreadPart = { ...PENDING, input: { task_id: "another-task" } };

    expect(findAdoption(messages(other), "m1", CALL_ID)).toBe(null);
  });
});
