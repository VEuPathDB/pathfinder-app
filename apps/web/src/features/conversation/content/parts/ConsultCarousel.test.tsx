/**
 * @vitest-environment jsdom
 */
import type { UIMessage } from "ai";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";

import { useConsultAnswersStore } from "@/state/useConsultAnswersStore";

import { CONSULT_SKIP_REASON } from "../../rail/consultActions";
import { buildChatRequestBody } from "../../runtime/buildRequestBody";
import {
  ChatHelpersProvider,
  type ChatHelpers,
} from "../../runtime/chatHelpersContext";
import { ConsultCarousel } from "./ConsultCarousel";
import { ConsultRecord } from "./ConsultRecap";
import { EMPTY_DRAFT } from "./consultDraft";
import { findPendingConsult, type PendingConsult } from "./consultData";

let mockIsRunning = false;

vi.mock("@assistant-ui/react", () => ({
  useAuiState: (
    select: (s: { message: { id: string }; thread: { isRunning: boolean } }) => unknown,
  ) => select({ message: { id: "m1" }, thread: { isRunning: mockIsRunning } }),
}));

const COMBINE_PROMPT = "How should I combine the two gene sets?";

function pendingMessage(): UIMessage {
  return {
    id: "m1",
    role: "assistant",
    parts: [
      {
        type: "tool-consult_user",
        toolCallId: "call_kQ8zvR2mTf",
        state: "approval-requested",
        approval: { id: "approval-1" },
        input: {
          questions: [
            {
              id: "combine_mode",
              kind: "single_choice",
              prompt: COMBINE_PROMPT,
              context: "Both sets come from the same organism.",
              options: [{ label: "Union" }, { label: "Intersect", recommended: true }],
              allowNotes: true,
            },
            {
              id: "anything_else",
              kind: "free_text",
              prompt: "Anything else I should know?",
              options: [],
              allowNotes: true,
            },
          ],
        },
      },
    ] as UIMessage["parts"],
  };
}

function pendingOf(message: UIMessage): PendingConsult {
  const pending = findPendingConsult(message);
  if (pending === null) throw new Error("the message carries no pending consult");
  return pending;
}

function chatStub(): ChatHelpers {
  return {
    id: "conv-1",
    messages: [],
    status: "ready",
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

function Carousel({ chat }: { chat: ChatHelpers }) {
  const [draft, setDraft] = useState(EMPTY_DRAFT);
  return (
    <ConsultCarousel
      pending={pendingOf(pendingMessage())}
      chat={chat}
      draft={draft}
      onDraft={setDraft}
    />
  );
}

function renderCarousel(chat: ChatHelpers = chatStub()): void {
  render(<Carousel chat={chat} />);
}

describe("a consult the researcher answered by typing", () => {
  it("lists its questions under the typed answer and offers no carousel", () => {
    const typed: UIMessage = {
      id: "u2",
      role: "user",
      parts: [{ type: "text", text: "Use the default range for both searches." }],
    };
    render(
      <ChatHelpersProvider
        value={{ ...chatStub(), messages: [pendingMessage(), typed] }}
      >
        <ConsultRecord toolCallId="call_kQ8zvR2mTf" />
      </ChatHelpersProvider>,
    );

    const card = screen.getByTestId("consult-set-aside");
    expect(card).toHaveTextContent("You answered in your next message.");
    expect(card).toHaveTextContent(COMBINE_PROMPT);
    expect(screen.queryByTestId("consult-next")).toBeNull();
    expect(screen.queryByRole("button", { name: "Union" })).toBeNull();
  });
});

describe("an open consult in the thread", () => {
  beforeEach(() => {
    mockIsRunning = false;
  });

  it("renders inline in the message thread when the turn is settled", () => {
    render(
      <ChatHelpersProvider value={{ ...chatStub(), messages: [pendingMessage()] }}>
        <ConsultRecord toolCallId="call_kQ8zvR2mTf" />
      </ChatHelpersProvider>,
    );

    expect(screen.getByTestId("consult-carousel")).toBeInTheDocument();
    expect(screen.getByTestId("consult-slide")).toHaveTextContent(COMBINE_PROMPT);
    expect(screen.getByTestId("consult-place")).toHaveTextContent("1 of 2");
  });

  it("hides the inline card while the thread is still running", () => {
    mockIsRunning = true;
    const { container } = render(
      <ChatHelpersProvider value={{ ...chatStub(), messages: [pendingMessage()] }}>
        <ConsultRecord toolCallId="call_kQ8zvR2mTf" />
      </ChatHelpersProvider>,
    );

    expect(container.innerHTML).toBe("");
  });
});

describe("the consult card names its own controls", () => {
  it("names its place among the questions", () => {
    renderCarousel();
    expect(screen.getByTestId("consult-place")).toHaveTextContent("1 of 2");
  });

  it("names each option button by its label alone", () => {
    renderCarousel();
    expect(screen.getByRole("button", { name: "Union" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Intersect" })).toBeInTheDocument();
  });

  it("reports the chosen option as pressed", () => {
    renderCarousel();
    const union = screen.getByRole("button", { name: "Union" });
    expect(union.getAttribute("aria-pressed")).toBe("false");
    fireEvent.click(union);
    expect(
      screen.getByRole("button", { name: "Union" }).getAttribute("aria-pressed"),
    ).toBe("true");
    expect(
      screen.getByRole("button", { name: "Intersect" }).getAttribute("aria-pressed"),
    ).toBe("false");
  });

  it("holds Next shut until the single-choice question has an answer", () => {
    renderCarousel();
    const next = screen.getByTestId("consult-next");
    expect(next).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Union" }));
    expect(screen.getByTestId("consult-next")).toBeEnabled();
  });

  it("names the note field", () => {
    renderCarousel();
    expect(screen.getByRole("textbox", { name: "Add a comment" })).toBeInTheDocument();
  });

  it("names a free-text answer field after its purpose", async () => {
    renderCarousel();
    fireEvent.click(screen.getByRole("button", { name: "Union" }));
    fireEvent.click(screen.getByTestId("consult-next"));
    expect(
      await screen.findByRole("textbox", { name: "Your answer" }),
    ).toBeInTheDocument();
  });
});

/** The message the SDK sends once the carousel answers the approval. */
function answeredMessage(): UIMessage {
  const message = pendingMessage();
  return {
    ...message,
    parts: [
      {
        ...message.parts[0],
        state: "approval-responded",
        approval: { id: "approval-1", approved: true },
      },
    ] as UIMessage["parts"],
  };
}

describe("the answers the carousel collects reach the turn", () => {
  beforeEach(() => {
    useConsultAnswersStore.setState({ byApprovalId: {} });
  });

  it("carries every answer on the request body built in the submit's own tick", async () => {
    renderCarousel();
    fireEvent.click(screen.getByRole("button", { name: "Union" }));
    fireEvent.click(screen.getByTestId("consult-next"));
    fireEvent.change(await screen.findByRole("textbox", { name: "Your answer" }), {
      target: { value: "nothing else" },
    });
    fireEvent.click(screen.getByTestId("consult-submit"));

    const body = buildChatRequestBody({
      conversationId: "conv-1",
      siteId: "plasmodb",
      id: "conv-1",
      trigger: "submit-message",
      messages: [answeredMessage()],
      baseBody: undefined,
    });
    expect(body.messages[0]?.parts[1]).toEqual({
      type: "data-user-question-answers",
      data: {
        toolCallId: "call_kQ8zvR2mTf",
        answers: [
          {
            questionId: "combine_mode",
            prompt: COMBINE_PROMPT,
            chosenLabels: ["Union"],
            note: "",
          },
          {
            questionId: "anything_else",
            prompt: "Anything else I should know?",
            chosenLabels: [],
            note: "nothing else",
          },
        ],
      },
    });
  });
});

describe("the consult card can be skipped", () => {
  beforeEach(() => {
    useConsultAnswersStore.setState({ byApprovalId: {} });
  });

  it("declines the questions with no answers from any slide", () => {
    const addToolApprovalResponse = vi.fn();
    renderCarousel({ ...chatStub(), addToolApprovalResponse });

    fireEvent.click(screen.getByRole("button", { name: "Skip" }));

    expect(addToolApprovalResponse.mock.calls).toEqual([
      [{ id: "approval-1", approved: false, reason: CONSULT_SKIP_REASON }],
    ]);
    expect(useConsultAnswersStore.getState().byApprovalId).toEqual({});
  });
});

function recommendedPendingMessage(count: 1 | 2): UIMessage {
  const questions = [
    {
      id: "stage",
      kind: "single_choice",
      prompt: "Which life stage should I prioritize?",
      options: [
        { label: "Asexual blood stage", recommended: true },
        { label: "Transmission stages" },
      ],
      allowNotes: true,
    },
    {
      id: "variation",
      kind: "single_choice",
      prompt: "Should candidates be conserved or polymorphic?",
      options: [
        { label: "Low variation (conserved)", recommended: true },
        { label: "High variation (immune pressure)" },
      ],
      allowNotes: true,
    },
  ].slice(0, count);
  return {
    id: "m1",
    role: "assistant",
    parts: [
      {
        type: "tool-consult_user",
        toolCallId: "call_rec_1",
        state: "approval-requested",
        approval: { id: "approval-rec" },
        input: { questions },
      },
    ] as UIMessage["parts"],
  };
}

function RecommendedCarousel({
  count,
  chat = chatStub(),
}: {
  count: 1 | 2;
  chat?: ChatHelpers;
}) {
  const [draft, setDraft] = useState(EMPTY_DRAFT);
  return (
    <ConsultCarousel
      pending={pendingOf(recommendedPendingMessage(count))}
      chat={chat}
      draft={draft}
      onDraft={setDraft}
    />
  );
}

describe("one-click recommended defaults", () => {
  beforeEach(() => {
    useConsultAnswersStore.setState({ byApprovalId: {} });
  });

  it("hides Use recommended when an unanswered question has no recommended default", () => {
    renderCarousel();
    expect(screen.getByTestId("consult-skip")).toHaveTextContent("Skip");
    expect(screen.queryByTestId("consult-use-recommended")).toBe(null);
  });

  it("uses singular vs plural headers based on question count", () => {
    const { rerender } = render(<RecommendedCarousel count={1} />);
    expect(screen.getByTestId("consult-carousel")).toHaveTextContent(
      "A quick question to narrow this down",
    );
    rerender(<RecommendedCarousel count={2} />);
    expect(screen.getByTestId("consult-carousel")).toHaveTextContent(
      "A few questions to narrow this down",
    );
  });

  it("submits recommended answers while preserving custom picks already chosen", () => {
    const addToolApprovalResponse = vi.fn();
    render(
      <RecommendedCarousel
        count={2}
        chat={{ ...chatStub(), addToolApprovalResponse }}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Transmission stages" }));
    fireEvent.click(screen.getByTestId("consult-use-recommended"));

    expect(addToolApprovalResponse.mock.calls).toEqual([
      [{ id: "approval-rec", approved: true }],
    ]);
    expect(useConsultAnswersStore.getState().answersFor("approval-rec")).toEqual([
      {
        questionId: "stage",
        prompt: "Which life stage should I prioritize?",
        chosenLabels: ["Transmission stages"],
        note: "",
      },
      {
        questionId: "variation",
        prompt: "Should candidates be conserved or polymorphic?",
        chosenLabels: ["Low variation (conserved)"],
        note: "",
      },
    ]);
  });
});
