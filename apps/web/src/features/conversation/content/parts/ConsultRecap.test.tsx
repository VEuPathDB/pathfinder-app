/**
 * @vitest-environment jsdom
 */
import type { UIMessage } from "ai";
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";

vi.mock("@assistant-ui/react", () => ({
  useAuiState: (
    select: (s: { message: { id: string }; thread: { isRunning: boolean } }) => unknown,
  ) => select({ message: { id: "m1" }, thread: { isRunning: false } }),
}));

import { ChatHelpersProvider } from "../../runtime/chatHelpersContext";
import { ConsultRecapView, ConsultRecord } from "./ConsultRecap";
import { findConsultRecap, type ConsultRecap } from "./consultData";
import { chatHelpersFor } from "./threadFixture";

const PROMPT =
  "For a febrile-versus-normal differential test, should I retain both " +
  "temperature-condition groups in the analysis?";

const CHOSEN = "Retain febrile and normal (recommended)";

function answeredMessage(): UIMessage {
  return {
    id: "m1",
    role: "assistant",
    parts: [
      {
        type: "tool-consult_user",
        toolCallId: "call_N1NVJP9yWQgucA4I5LWpfvbH",
        state: "output-available",
        input: {
          questions: [
            {
              id: "comparison_scope",
              kind: "single_choice",
              prompt: PROMPT,
              context: "The study has an exact temperature_condition variable.",
              options: [{ label: CHOSEN }, { label: "Febrile-only subset" }],
              allowNotes: true,
            },
          ],
        },
        output: [
          {
            questionId: "comparison_scope",
            prompt: PROMPT,
            chosenLabels: [CHOSEN],
            note: "",
          },
        ],
      },
    ] as UIMessage["parts"],
  };
}

function recapOf(message: UIMessage): ConsultRecap {
  const recap = findConsultRecap(message);
  if (recap === null) throw new Error("the message carries no consult recap");
  return recap;
}

describe("ConsultRecapView", () => {
  it("renders the label the user chose, not the empty placeholder", () => {
    render(<ConsultRecapView recap={recapOf(answeredMessage())} />);
    const recap = screen.getByTestId("consult-recap");
    expect(recap).toHaveTextContent(PROMPT);
    expect(recap).toHaveTextContent(CHOSEN);
  });

  it("heads the card Your answers and lays each pair out as Q: then A:", () => {
    render(<ConsultRecapView recap={recapOf(answeredMessage())} />);
    const recap = screen.getByTestId("consult-recap");
    expect(recap.textContent).toBe(`Your answersQ: ${PROMPT}A: ${CHOSEN}`);
    expect(screen.getByTestId("consult-recap-question").textContent).toBe(
      `Q: ${PROMPT}`,
    );
    expect(screen.getByTestId("consult-recap-answer").textContent).toBe(`A: ${CHOSEN}`);
  });

  it("keeps a block gap between one pair and the next", () => {
    render(<ConsultRecapView recap={recapOf(answeredMessage())} />);
    expect(screen.getByTestId("consult-recap-pairs")).toHaveClass("space-y-3");
    expect(screen.getAllByTestId("consult-recap-question")).toHaveLength(1);
  });

  it("writes the note beside the labels the user picked", () => {
    const questions = recapOf(answeredMessage()).questions;
    render(
      <ConsultRecapView
        recap={{
          questions,
          answers: [
            {
              questionId: "comparison_scope",
              prompt: PROMPT,
              chosenLabels: [CHOSEN],
              note: "only the 2016 cohort",
            },
          ],
        }}
      />,
    );
    expect(screen.getByTestId("consult-recap-answer").textContent).toBe(
      `A: ${CHOSEN} (only the 2016 cohort)`,
    );
  });

  it("writes the unanswered placeholder in ASCII", () => {
    const questions = recapOf(answeredMessage()).questions;
    render(<ConsultRecapView recap={{ questions, answers: [] }} />);
    const text = screen.getByTestId("consult-recap").textContent;
    expect(text).toBe(`Your answersQ: ${PROMPT}A: -`);
    expect(text).not.toMatch(/[^\x20-\x7e]/);
  });
});

function pendingConsultMessage(extraParts: UIMessage["parts"] = []): UIMessage {
  return {
    id: "m1",
    role: "assistant",
    parts: [
      {
        type: "tool-consult_user",
        toolCallId: "call_N1NVJP9yWQgucA4I5LWpfvbH",
        state: "approval-requested",
        approval: { id: "call_N1NVJP9yWQgucA4I5LWpfvbH" },
        input: {
          questions: [
            {
              id: "comparison_scope",
              kind: "single_choice",
              prompt: PROMPT,
              options: [{ label: CHOSEN }, { label: "Febrile-only subset" }],
              allowNotes: true,
            },
          ],
        },
      },
      ...extraParts,
    ],
  };
}

describe("ConsultRecord", () => {
  it("renders nothing when a recorded approval closed the card before output arrives", () => {
    const msg = pendingConsultMessage([
      {
        type: "data-tool-approval",
        id: "call_N1NVJP9yWQgucA4I5LWpfvbH",
        data: {
          toolCallId: "call_N1NVJP9yWQgucA4I5LWpfvbH",
          approvalId: "call_N1NVJP9yWQgucA4I5LWpfvbH",
          approved: true,
        },
      },
    ]);
    const { container } = render(
      <ChatHelpersProvider value={chatHelpersFor([msg])}>
        <ConsultRecord toolCallId="call_N1NVJP9yWQgucA4I5LWpfvbH" />
      </ChatHelpersProvider>,
    );
    expect(container).toBeEmptyDOMElement();
  });

  it("renders skipped notice when the consult was skipped locally or via recorded denial", () => {
    const denied = pendingConsultMessage([
      {
        type: "data-tool-approval",
        id: "call_N1NVJP9yWQgucA4I5LWpfvbH",
        data: {
          toolCallId: "call_N1NVJP9yWQgucA4I5LWpfvbH",
          approvalId: "call_N1NVJP9yWQgucA4I5LWpfvbH",
          approved: false,
          reason: "The user skipped these questions.",
        },
      },
    ]);
    render(
      <ChatHelpersProvider value={chatHelpersFor([denied])}>
        <ConsultRecord toolCallId="call_N1NVJP9yWQgucA4I5LWpfvbH" />
      </ChatHelpersProvider>,
    );
    const skipped = screen.getByTestId("consult-skipped");
    expect(skipped).toHaveTextContent("Skipped questions (using defaults)");
    expect(skipped).toHaveTextContent(PROMPT);
  });

  it("renders set-aside notice when answered in a later user message", () => {
    const msg = pendingConsultMessage();
    const reply: UIMessage = {
      id: "u2",
      role: "user",
      parts: [{ type: "text", text: "Retain both please" }],
    };
    render(
      <ChatHelpersProvider value={chatHelpersFor([msg, reply])}>
        <ConsultRecord toolCallId="call_N1NVJP9yWQgucA4I5LWpfvbH" />
      </ChatHelpersProvider>,
    );
    expect(screen.getByTestId("consult-set-aside")).toBeInTheDocument();
  });
});
