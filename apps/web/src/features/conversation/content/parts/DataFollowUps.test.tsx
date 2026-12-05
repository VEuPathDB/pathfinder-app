/**
 * @vitest-environment jsdom
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {
  AssistantRuntimeProvider,
  ThreadPrimitive,
  useExternalStoreRuntime,
} from "@assistant-ui/react";
import type { ThreadMessageLike } from "@assistant-ui/react";
import type { UIMessage } from "ai";
import type { FollowUpRows } from "@strategist/shared";

vi.mock("sonner", () => ({
  toast: { error: vi.fn(), success: vi.fn(), message: vi.fn() },
  Toaster: () => null,
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  usePathname: () => "/conversation/conv-1",
}));

import { createTestWrapper } from "@/lib/query/testing";
import { useThreadModeStore } from "@/state/useThreadModeStore";

import { ReadOnlyThreadProvider } from "../../readOnlyThread";
import { ChatHelpersProvider } from "../../runtime/chatHelpersContext";
import { AssistantMessage, UserMessage } from "../MessageRenderer";
import { chatHelpersFor } from "./threadFixture";

type Content = Exclude<ThreadMessageLike["content"], string>;

const ROWS: FollowUpRows = {
  issued: 3,
  rows: [
    {
      id: "r1",
      label: "Keep those expressed in blood stages",
      kind: "add_step",
      searchName: "GenesByRNASeqPercentile",
      operator: "INTERSECT",
      count: 410,
    },
    {
      id: "r2",
      label: "Remove those with a human ortholog",
      kind: "add_step",
      searchName: "GenesByOrthologPattern",
      operator: "MINUS",
      count: null,
    },
    {
      id: "r3",
      label: "Finish the rest with your best guesses",
      kind: "finish",
    },
  ],
};

const EXPLORE_ROWS: FollowUpRows = {
  issued: 2,
  rows: [
    {
      id: "r1",
      label: "Build a strategy from this: Signal peptides",
      kind: "build",
      reading: "Signal peptides",
      count: 479,
    },
    { id: "r2", label: "Which of these are expressed in blood stages?", kind: "ask" },
  ],
};

const FOLLOW_UPS = { type: "data-follow-ups" as const, data: ROWS };
const RESULT_LINE = {
  type: "data-result-line" as const,
  data: {
    size: "479 genes",
    siteName: "PlasmoDB",
    downloadUrl: "/strategist/api/v1/exports/conversations/c1/result?format=csv",
    url: "https://qa.plasmodb.org/plasmo.qa/app/workspace/strategies/42/9001",
  },
};
const REPLY = { type: "text" as const, text: "I started with secreted proteins." };

function parkedCard(): UIMessage {
  return {
    id: "m9",
    role: "assistant",
    parts: [
      {
        type: "tool-clear_strategy",
        toolCallId: "call-1",
        state: "approval-requested",
        approval: { id: "approval-1" },
        input: {},
      },
    ] as UIMessage["parts"],
  };
}

interface ThreadProps {
  messages: ThreadMessageLike[];
  running?: boolean;
  readOnly?: boolean;
  chatMessages?: UIMessage[];
  sendMessage?: () => Promise<void>;
}

function Thread({
  messages,
  running = false,
  readOnly = false,
  chatMessages = [],
  sendMessage = async () => {},
}: ThreadProps) {
  const runtime = useExternalStoreRuntime<ThreadMessageLike>({
    messages,
    isRunning: running,
    convertMessage: (message) => message,
    onNew: async () => undefined,
  });
  const chat = { ...chatHelpersFor(chatMessages), sendMessage };
  const { Wrapper } = createTestWrapper();
  return (
    <Wrapper>
      <ReadOnlyThreadProvider value={readOnly}>
        <AssistantRuntimeProvider runtime={runtime}>
          <ChatHelpersProvider value={chat}>
            <ThreadPrimitive.Messages components={{ AssistantMessage, UserMessage }} />
          </ChatHelpersProvider>
        </AssistantRuntimeProvider>
      </ReadOnlyThreadProvider>
    </Wrapper>
  );
}

function reply(content: Content): ThreadMessageLike {
  return { role: "assistant", content };
}

function rowButtons(): HTMLElement[] {
  return within(screen.getByTestId("follow-ups")).getAllByRole("button");
}

describe("DataFollowUps", () => {
  afterEach(() => {
    useThreadModeStore.setState({ modes: {} });
  });

  it("draws the rows under the reply even when the part arrived first", () => {
    render(<Thread messages={[reply([FOLLOW_UPS, REPLY])]} />);

    const rows = screen.getByTestId("follow-ups");
    const text = screen.getByText("I started with secreted proteins.");
    expect(text.compareDocumentPosition(rows)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  });

  it("draws each row with its return arrow, its label and its measured count", () => {
    render(<Thread messages={[reply([REPLY, FOLLOW_UPS])]} />);

    const rows = rowButtons();
    expect(rows.map((row) => row.textContent)).toEqual([
      "Keep those expressed in blood stages410 genes",
      "Remove those with a human ortholog",
      "Finish the rest with your best guesses",
    ]);
    for (const row of rows) {
      expect(row.querySelector("[data-testid='follow-up-arrow']")).not.toBeNull();
    }
  });

  it("draws a change row's exact action under its label", () => {
    const change: FollowUpRows = {
      issued: 1,
      rows: [
        {
          id: "r1",
          label: "Require high expression in both sexes",
          kind: "change_value",
          targetStepId: "step_a",
          targetRevision: "abc",
          actionWords:
            "Set Samples to male gametocyte, female gametocyte in Expression",
        },
      ],
    };
    render(
      <Thread messages={[reply([REPLY, { type: "data-follow-ups", data: change }])]} />,
    );

    const [row] = rowButtons();
    expect(row).toHaveAccessibleName(/^Require high expression in both sexes/);
    expect(screen.getByTestId("follow-up-action")).toHaveTextContent(
      "Set Samples to male gametocyte, female gametocyte in Expression",
    );
  });

  it("draws a change row's action once when its label already says it", () => {
    const words = "Set Version to SignalP-6.0 in Predicted signal peptide";
    const stored: FollowUpRows = {
      issued: 1,
      rows: [
        {
          id: "r1",
          label: words,
          kind: "change_value",
          targetStepId: "step_a",
          targetRevision: "abc",
          actionWords: words,
        },
      ],
    };
    render(
      <Thread messages={[reply([REPLY, { type: "data-follow-ups", data: stored }])]} />,
    );

    expect([
      rowButtons().map((row) => row.textContent),
      screen.queryAllByTestId("follow-up-action").length,
    ]).toEqual([[words], 0]);
  });

  it("shows no count for a row whose count was not measured, nor for the finish row", () => {
    render(<Thread messages={[reply([REPLY, FOLLOW_UPS])]} />);

    const counts = screen.getAllByTestId("follow-up-count");
    expect(counts.map((count) => count.textContent)).toEqual(["410 genes"]);
  });

  it("names one gene in the singular", () => {
    const one: FollowUpRows = {
      issued: 1,
      rows: [{ ...ROWS.rows![0]!, count: 1 }],
    };
    render(
      <Thread messages={[reply([REPLY, { type: "data-follow-ups", data: one }])]} />,
    );

    expect(screen.getByTestId("follow-up-count")).toHaveTextContent("1 gene");
  });

  it("sends the row's label as the message and its id in the body", async () => {
    const user = userEvent.setup();
    const sendMessage = vi.fn(async () => {});
    render(
      <Thread messages={[reply([REPLY, FOLLOW_UPS])]} sendMessage={sendMessage} />,
    );

    await user.click(
      screen.getByRole("button", { name: /Keep those expressed in blood stages/ }),
    );

    expect(sendMessage).toHaveBeenCalledWith(
      { text: "Keep those expressed in blood stages" },
      { body: { rowId: "r1" } },
    );
  });

  it("sends the finish row's words with its own id", async () => {
    const user = userEvent.setup();
    const sendMessage = vi.fn(async () => {});
    render(
      <Thread messages={[reply([REPLY, FOLLOW_UPS])]} sendMessage={sendMessage} />,
    );

    await user.click(
      screen.getByRole("button", { name: "Finish the rest with your best guesses" }),
    );

    expect(sendMessage).toHaveBeenCalledWith(
      { text: "Finish the rest with your best guesses" },
      { body: { rowId: "r3" } },
    );
  });

  it("keeps the rows of an earlier reply but no longer takes a click on them", () => {
    const later = reply([{ type: "text", text: "Done." }]);
    render(
      <Thread
        messages={[
          reply([REPLY, FOLLOW_UPS]),
          { role: "user", content: [{ type: "text", text: "Keep those" }] },
          later,
        ]}
      />,
    );

    expect(rowButtons()).toHaveLength(3);
    for (const row of rowButtons()) expect(row).toBeDisabled();
  });

  it("takes a click on the rows of the newest reply", () => {
    render(
      <Thread
        messages={[
          reply([{ type: "text", text: "Hello." }]),
          { role: "user", content: [{ type: "text", text: "Find kinases" }] },
          reply([REPLY, FOLLOW_UPS]),
        ]}
      />,
    );

    for (const row of rowButtons()) expect(row).toBeEnabled();
  });

  it("takes no click while a card waits for an answer", () => {
    render(
      <Thread messages={[reply([REPLY, FOLLOW_UPS])]} chatMessages={[parkedCard()]} />,
    );

    for (const row of rowButtons()) expect(row).toBeDisabled();
  });

  it("takes no click on an earlier reply's rows while a turn runs", () => {
    render(
      <Thread
        messages={[
          reply([REPLY, FOLLOW_UPS]),
          { role: "user", content: [{ type: "text", text: "Keep those" }] },
          reply([{ type: "text", text: "Working" }]),
        ]}
        running
      />,
    );

    for (const row of rowButtons()) expect(row).toBeDisabled();
  });

  it("waits to draw the rows and the result line while the turn streams", () => {
    render(<Thread messages={[reply([FOLLOW_UPS, RESULT_LINE, REPLY])]} running />);

    expect([
      screen.queryAllByTestId("follow-ups"),
      screen.queryAllByTestId("result-line"),
    ]).toEqual([[], []]);
  });

  it("draws the result line and then the rows after the last text once the turn ends", () => {
    render(<Thread messages={[reply([FOLLOW_UPS, RESULT_LINE, REPLY])]} />);

    const text = screen.getByText("I started with secreted proteins.");
    const line = screen.getByTestId("result-line");
    const rows = screen.getByTestId("follow-ups");
    expect([
      text.compareDocumentPosition(line),
      line.compareDocumentPosition(rows),
    ]).toEqual([Node.DOCUMENT_POSITION_FOLLOWING, Node.DOCUMENT_POSITION_FOLLOWING]);
  });

  it("draws the rows after the last group of a turn that ended without text", () => {
    const group = {
      type: "data-work-lines" as const,
      data: {
        lines: [
          {
            action: "Searched PlasmoDB: Genes with a signal peptide",
            result: "479 genes",
            status: "ok" as const,
            callIds: ["call_find"],
          },
        ],
      },
    };
    const turn = { id: "m1", role: "assistant", parts: [group, FOLLOW_UPS] };
    render(
      <Thread
        messages={[{ id: "m1", role: "assistant", content: [group, FOLLOW_UPS] }]}
        chatMessages={[turn as UIMessage]}
      />,
    );

    const lines = screen.getByTestId("work-group");
    expect(lines.compareDocumentPosition(screen.getByTestId("follow-ups"))).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING,
    );
  });

  it("takes no click in a shared thread", () => {
    render(<Thread messages={[reply([REPLY, FOLLOW_UPS])]} readOnly />);

    for (const row of rowButtons()) expect(row).toBeDisabled();
  });

  it("draws only the last rows a reply stored", () => {
    const later: FollowUpRows = {
      issued: 4,
      rows: [
        { id: "r4", label: "Finish the rest with your best guesses", kind: "finish" },
      ],
    };
    render(
      <Thread
        messages={[
          reply([FOLLOW_UPS, REPLY, { type: "data-follow-ups", data: later }]),
        ]}
      />,
    );

    expect(rowButtons().map((row) => row.textContent)).toEqual([
      "Finish the rest with your best guesses",
    ]);
  });

  it("draws nothing for a reply that stored no rows", () => {
    render(
      <Thread
        messages={[
          reply([REPLY, { type: "data-follow-ups", data: { issued: 3, rows: [] } }]),
        ]}
      />,
    );

    expect(screen.queryAllByTestId("follow-ups")).toHaveLength(0);
  });

  it("draws the reply and no rows when the rows do not match their schema", () => {
    render(
      <Thread
        messages={[reply([REPLY, { type: "data-follow-ups", data: { rows: "none" } }])]}
      />,
    );

    expect(screen.getByText("I started with secreted proteins.")).toBeInTheDocument();
    expect(screen.queryAllByTestId("follow-ups")).toHaveLength(0);
  });

  it("draws a stored part's other rows when one row is of a retired kind", () => {
    const stored = {
      issued: 2,
      rows: [
        ROWS.rows?.[0],
        { id: "r2", label: "Export the current result", kind: "other" },
      ],
    };
    render(
      <Thread messages={[reply([REPLY, { type: "data-follow-ups", data: stored }])]} />,
    );

    expect(rowButtons().map((row) => row.textContent)).toEqual([
      "Keep those expressed in blood stages410 genes",
    ]);
  });

  it("switches the thread to Build before it sends a build row", async () => {
    const user = userEvent.setup();
    useThreadModeStore.setState({ modes: { "conv-1": "explore" } });
    const modesAtSend: (string | undefined)[] = [];
    const sendMessage = vi.fn(async () => {
      modesAtSend.push(useThreadModeStore.getState().modes["conv-1"]);
    });
    render(
      <Thread
        messages={[reply([REPLY, { type: "data-follow-ups", data: EXPLORE_ROWS }])]}
        sendMessage={sendMessage}
      />,
    );

    await user.click(screen.getByRole("button", { name: /Signal peptides/ }));

    expect(sendMessage).toHaveBeenCalledWith(
      { text: "Build a strategy from this: Signal peptides" },
      { body: { rowId: "r1" } },
    );
    expect(modesAtSend).toEqual(["build"]);
  });

  it("sends a question row in the thread's own mode", async () => {
    const user = userEvent.setup();
    useThreadModeStore.setState({ modes: { "conv-1": "explore" } });
    const sendMessage = vi.fn(async () => {});
    render(
      <Thread
        messages={[reply([REPLY, { type: "data-follow-ups", data: EXPLORE_ROWS }])]}
        sendMessage={sendMessage}
      />,
    );

    await user.click(screen.getByRole("button", { name: /blood stages/ }));

    expect(useThreadModeStore.getState().modes["conv-1"]).toBe("explore");
    expect(screen.getAllByTestId("follow-up-count").map((c) => c.textContent)).toEqual([
      "479 genes",
    ]);
    expect(screen.queryAllByTestId("follow-up-switch")).toHaveLength(0);
  });

  it("notes beside a question row that it switches a Build thread to Auto", () => {
    useThreadModeStore.setState({ modes: { "conv-1": "build" } });
    render(
      <Thread
        messages={[reply([REPLY, { type: "data-follow-ups", data: EXPLORE_ROWS }])]}
      />,
    );

    expect(
      screen.getAllByTestId("follow-up-switch").map((note) => note.textContent),
    ).toEqual(["(switches to Auto)"]);
    expect(screen.getByRole("button", { name: /blood stages/ })).toHaveAccessibleName(
      "Which of these are expressed in blood stages? (switches to Auto)",
    );
  });

  it("switches a Build thread to Auto before it sends a question row", async () => {
    const user = userEvent.setup();
    useThreadModeStore.setState({ modes: { "conv-1": "build" } });
    const modesAtSend: (string | undefined)[] = [];
    const sendMessage = vi.fn(async () => {
      modesAtSend.push(useThreadModeStore.getState().modes["conv-1"]);
    });
    render(
      <Thread
        messages={[reply([REPLY, { type: "data-follow-ups", data: EXPLORE_ROWS }])]}
        sendMessage={sendMessage}
      />,
    );

    await user.click(screen.getByRole("button", { name: /blood stages/ }));

    expect(sendMessage).toHaveBeenCalledWith(
      { text: "Which of these are expressed in blood stages?" },
      { body: { rowId: "r2" } },
    );
    expect(modesAtSend).toEqual(["auto"]);
  });
});
