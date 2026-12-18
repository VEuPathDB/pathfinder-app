/**
 * @vitest-environment jsdom
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {
  AssistantRuntimeProvider,
  ThreadPrimitive,
  useExternalStoreRuntime,
} from "@assistant-ui/react";
import type { ThreadMessageLike } from "@assistant-ui/react";
import type { UIMessage } from "ai";
import type { WorkLine } from "@strategist/shared";

vi.mock("sonner", () => ({
  toast: { error: vi.fn(), success: vi.fn(), message: vi.fn() },
  Toaster: () => null,
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  usePathname: () => "/conversation/conv-1",
}));

import { DEFAULT_MODEL } from "@/lib/models/__fixtures__/models";
import { useSettingsStore } from "@/state/useSettingsStore";

import { ChatHelpersProvider, type ChatHelpers } from "../runtime/chatHelpersContext";
import { AssistantMessage, UserMessage } from "./MessageRenderer";
import { chatHelpersFor } from "./parts/threadFixture";

type Content = Exclude<ThreadMessageLike["content"], string>;

const SEARCHED: WorkLine = {
  action: "Searched PlasmoDB: Genes with a signal peptide",
  result: "479 genes",
  reason: null,
  status: "ok",
  callIds: ["call_search"],
};

const NARROWED: WorkLine = {
  action: "Added a step: Genes with a transmembrane domain",
  result: "212 genes",
  reason: null,
  status: "ok",
  callIds: ["call_add"],
};

function text(words: string) {
  return { type: "text" as const, text: words };
}

function group(id: string, lines: WorkLine[]) {
  return { type: "data-work-lines" as const, id, data: { lines } };
}

const TIMELINE = [
  text("Looking for secreted proteins"),
  group("work-lines-call_find", [SEARCHED]),
  text("Too broad"),
  group("work-lines-call_add", [NARROWED]),
  text("Here is what you have"),
];

function sdkPart(part: Content[number]) {
  return part.type === "tool-call"
    ? {
        type: `tool-${part.toolName}`,
        toolCallId: part.toolCallId,
        state: "output-available",
        input: {},
        output: "",
      }
    : part;
}

function Thread({
  content,
  running = false,
  status = "ready",
}: {
  content: Content;
  running?: boolean;
  status?: ChatHelpers["status"];
}) {
  const runtime = useExternalStoreRuntime<ThreadMessageLike>({
    messages: [{ id: "m1", role: "assistant", content }],
    isRunning: running,
    convertMessage: (message) => message,
    onNew: async () => undefined,
  });
  const turn = {
    id: "m1",
    role: "assistant",
    parts: content.map(sdkPart),
  } as unknown as UIMessage;
  const chat = { ...chatHelpersFor([turn]), status };
  return (
    <AssistantRuntimeProvider runtime={runtime}>
      <ChatHelpersProvider value={chat}>
        <ThreadPrimitive.Messages components={{ AssistantMessage, UserMessage }} />
      </ChatHelpersProvider>
    </AssistantRuntimeProvider>
  );
}

function order(): string[] {
  const nodes = document.querySelectorAll(
    "[data-testid='work-group'], [data-testid='thought'], .prose > p",
  );
  return [...nodes].map((node) => {
    const kind = node.getAttribute("data-testid");
    if (kind === "work-group") {
      return `group: ${node.querySelector("[data-testid='work-line-text']")?.textContent ?? ""}`;
    }
    if (kind === "thought") {
      return `thought: ${node.querySelector("button")?.textContent ?? ""}`;
    }
    return node.textContent;
  });
}

beforeEach(() => {
  useSettingsStore.setState({ showRawToolCalls: false, showTokenUsage: false });
});

describe("a turn read as a timeline", () => {
  it("draws its talk and its groups in the order the stream sent them", () => {
    render(<Thread content={TIMELINE} />);

    expect(order()).toEqual([
      "Looking for secreted proteins",
      "group: Searched PlasmoDB: Genes with a signal peptide",
      "Too broad",
      "group: Added a step: Genes with a transmembrane domain",
      "Here is what you have",
    ]);
  });

  it("draws nothing for a group whose calls moved to a later group", () => {
    render(
      <Thread
        content={[
          text("Looking"),
          group("work-lines-call_find", []),
          group("work-lines-call_add", [NARROWED]),
        ]}
      />,
    );

    expect(order()).toEqual([
      "Looking",
      "group: Added a step: Genes with a transmembrane domain",
    ]);
  });

  it("shows a finished group as its lines, with no fold over the turn", () => {
    render(<Thread content={TIMELINE} />);

    expect(screen.getAllByTestId("work-group")).toHaveLength(2);
    expect(
      screen.getAllByTestId("work-line-result").map((node) => node.textContent),
    ).toEqual(["479 genes", "212 genes"]);
    expect(document.body).not.toHaveTextContent(/more step/);
  });

  it("shows a running line of the live turn in its own words with its elapsed time", () => {
    const searching: WorkLine = {
      ...NARROWED,
      action: "Searching PlasmoDB",
      result: null,
      status: "running",
    };
    render(
      <Thread
        content={[text("Looking"), group("work-lines-call_add", [searching])]}
        running
        status="streaming"
      />,
    );

    expect(screen.getByTestId("work-line-text")).toHaveTextContent(
      "Searching PlasmoDB",
    );
    expect(screen.getByTestId("work-line-status")).toHaveAttribute(
      "data-status",
      "running",
    );
    expect(screen.getByTestId("work-line-elapsed")).toHaveTextContent(/^\d+s$/);
  });

  it("shows the turn's model and totals after the turn when the switch is on", () => {
    useSettingsStore.setState({ showTokenUsage: true });
    const usage = {
      type: "data-lead-usage" as const,
      id: "lu_1",
      data: { modelId: DEFAULT_MODEL.id, tokens: 41800, costUsd: "0.0131" },
    };
    render(<Thread content={[...TIMELINE, usage]} />);

    expect(screen.getByTestId("trace-usage")).toHaveTextContent(
      `${DEFAULT_MODEL.modelName} - 41.8K, 1 credit`,
    );
  });

  it("prints no usage line while the switch is off", () => {
    const usage = {
      type: "data-lead-usage" as const,
      id: "lu_1",
      data: { modelId: DEFAULT_MODEL.id, tokens: 41800, costUsd: "0.0131" },
    };
    render(<Thread content={[...TIMELINE, usage]} />);

    expect(screen.queryAllByTestId("trace-usage")).toHaveLength(0);
  });

  it("draws an exhibit where its tool ran, before the talk that follows", () => {
    const memory = {
      type: "data-memory-retrieved" as const,
      data: {
        memories: [
          {
            key: "k1",
            kind: "preference",
            name: "default organism",
            summary: "",
            createdAt: "2026-09-13T12:00:00Z",
          },
        ],
      },
    };
    render(
      <Thread content={[text("Recalling"), memory, text("Here is what you have")]} />,
    );

    const exhibit = screen.getByTestId("data-memory-retrieved");
    const after = screen.getByText("Here is what you have");
    expect(exhibit.compareDocumentPosition(after)).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING,
    );
  });
});

function thought(words: string) {
  return { type: "reasoning" as const, text: words };
}

function lookup(toolCallId: string, toolName: string) {
  return { type: "tool-call" as const, toolCallId, toolName, args: {}, result: "" };
}

function said(toolCallId: string) {
  return {
    type: "data-tool-summary" as const,
    data: { toolCallId, action: "Read the record types", status: "ok" },
  };
}

function readLine(action: string, toolCallId: string): WorkLine {
  return { action, result: null, reason: null, status: "ok", callIds: [toolCallId] };
}

const EXPORTED = readLine("Exported step 227479970 as CSV", "call_export");

const PLANNED = "**Building a strategy for records**\n\nI need the record types first.";
const SEARCHED_FOR =
  "**Searching for gene patterns**\n\nAn ortholog pattern search fits.";
const ORTHOLOGS = "**Looking into ortholog patterns**\n\nI will exclude the fungi.";

const LUNA_BUILD_TURN = [
  thought(PLANNED),
  lookup("call_types", "get_record_types"),
  said("call_types"),
  group("work-lines-call_types", [readLine("Read the record types", "call_types")]),
  thought(SEARCHED_FOR),
  lookup("call_find", "search_for_searches"),
  group("work-lines-call_find", [readLine("Ran a search lookup", "call_find")]),
  thought(""),
  thought(ORTHOLOGS),
  lookup("call_build", "build_strategy"),
  group("work-lines-call_build", [NARROWED]),
  thought("**Evaluating strategy parameters**\n\nThe check should name the organism."),
  lookup("call_check", "check_strategy"),
  lookup("call_export", "export_result"),
  group("work-lines-call_check", [
    readLine("Checked the strategy", "call_check"),
    EXPORTED,
  ]),
  thought("**Considering user options**\n\nTwo rows will do."),
  text("Here are the 375 genes"),
];

describe("a turn's thoughts", () => {
  it("draws every thought where it ran, between the lines around it", () => {
    render(<Thread content={LUNA_BUILD_TURN} />);

    expect(order()).toEqual([
      "thought: Building a strategy for records",
      "group: Read the record types",
      "thought: Searching for gene patterns",
      "group: Ran a search lookup",
      "thought: Looking into ortholog patterns",
      "group: Added a step: Genes with a transmembrane domain",
      "thought: Evaluating strategy parameters",
      "group: Checked the strategy",
      "thought: Considering user options",
      "Here are the 375 genes",
    ]);
  });

  it("collapses thoughts by default, opens merged run on click, and folds back on second click", async () => {
    render(
      <Thread
        content={[
          thought(PLANNED),
          thought(SEARCHED_FOR),
          thought(""),
          thought(ORTHOLOGS),
          lookup("call_build", "build_strategy"),
          group("work-lines-call_build", [NARROWED]),
        ]}
      />,
    );

    const toggle = screen.getByRole("button", {
      name: /Building a strategy for records/,
    });
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(screen.queryByTestId("thinking-body")).toBeNull();

    await userEvent.click(toggle);
    const body = screen.getByTestId("thinking-body");
    await within(body).findByText("I will exclude the fungi.");
    expect(
      [...body.querySelectorAll("[data-streamdown='strong']")].map(
        (node) => node.textContent,
      ),
    ).toEqual(["Searching for gene patterns", "Looking into ortholog patterns"]);
    expect(body.textContent).toBe(
      [
        "I need the record types first.",
        "Searching for gene patterns",
        "An ortholog pattern search fits.",
        "Looking into ortholog patterns",
        "I will exclude the fungi.",
      ].join(""),
    );

    await userEvent.click(toggle);
    expect(screen.queryByTestId("thinking-body")).toBeNull();
  });

  it("keeps interleaved thinking apart when a line sits between them", () => {
    render(
      <Thread
        content={[
          thought("I should read the record types before I search."),
          lookup("toolu_1", "get_record_types"),
          group("work-lines-toolu_1", [readLine("Read the record types", "toolu_1")]),
          thought("The signal peptide search takes the organism."),
          lookup("toolu_2", "build_strategy"),
          group("work-lines-toolu_2", [NARROWED]),
        ]}
      />,
    );

    expect(order()).toEqual([
      "thought: I should read the record types before I search.",
      "group: Read the record types",
      "thought: The signal peptide search takes the organism.",
      "group: Added a step: Genes with a transmembrane domain",
    ]);
  });

  it("keeps two thoughts apart when talk sits between them", () => {
    render(
      <Thread content={[thought(PLANNED), text("Looking"), thought(SEARCHED_FOR)]} />,
    );

    expect(order()).toEqual([
      "thought: Building a strategy for records",
      "Looking",
      "thought: Searching for gene patterns",
    ]);
  });

  it("draws one thinking line, with the model's icon, while a thought streams", () => {
    render(
      <Thread
        content={[
          thought(PLANNED),
          lookup("call_types", "get_record_types"),
          {
            type: "data-turn-status" as const,
            data: { label: "Thinking...", model: "openai:gpt-6-luna" },
          },
          thought("I am reading"),
        ]}
        running
        status="streaming"
      />,
    );

    expect([
      order(),
      screen.getAllByText(/^Thinking\.\.\./).length,
      screen.getByTestId("thinking-line").textContent,
      screen.getAllByTestId("thinking-icon").length,
    ]).toEqual([["thought: Building a strategy for records"], 1, "Thinking...", 2]);
  });

  it("keeps a turn status other than thinking as the one live line", () => {
    render(
      <Thread
        content={[
          {
            type: "data-turn-status" as const,
            data: { label: "Waiting for PlasmoDB", model: "openai:gpt-6-luna" },
          },
          thought("I am reading"),
        ]}
        running
        status="streaming"
      />,
    );

    expect([
      screen.getByTestId("assistant-status").textContent,
      screen.queryAllByTestId("thinking-line"),
      screen.queryAllByText(/^Thinking\.\.\./),
    ]).toEqual(["Waiting for PlasmoDB", [], []]);
  });

  it("draws a site wait on the line of the call that waits, and on no other", () => {
    const waits: WorkLine = {
      ...SEARCHED,
      status: "running",
      result: null,
      waiting: "Waiting for PlasmoDB",
    };
    const reads: WorkLine = { ...NARROWED, status: "running", result: null };
    render(
      <Thread
        content={[
          lookup("call_count", "count_search"),
          lookup("call_add", "apply_operations"),
          group("work-lines-call_count", [waits, reads]),
        ]}
        running
        status="streaming"
      />,
    );

    expect([
      screen.queryAllByTestId("assistant-status").length,
      screen
        .getAllByTestId("work-line")
        .map((line) => [
          within(line).queryByTestId("work-line-waiting")?.textContent ?? null,
          within(line).queryAllByTestId("work-line-elapsed").length,
        ]),
    ]).toEqual([
      0,
      [
        ["Waiting for PlasmoDB", 0],
        [null, 1],
      ],
    ]);
  });

  it("draws a streaming thought that is no longer last as a finished thought", () => {
    render(
      <Thread
        content={[
          {
            ...thought("**Weighing the filter**\n\nIt keeps blood stages."),
            status: { type: "running" },
          },
          text("Here"),
        ]}
        running
        status="streaming"
      />,
    );

    expect([order(), screen.queryAllByTestId("thinking-line")]).toEqual([
      ["thought: Weighing the filter"],
      [],
    ]);
  });

  it("counts the quiet from the moment a streamed reply ends", () => {
    vi.useFakeTimers({ toFake: ["Date", "setInterval", "clearInterval"] });
    const reply = (state: "running" | "complete") => ({
      ...text("Here"),
      status: { type: state },
    });
    const view = render(
      <Thread content={[reply("running")]} running status="streaming" />,
    );
    act(() => {
      vi.advanceTimersByTime(20_000);
    });

    view.rerender(<Thread content={[reply("complete")]} running status="streaming" />);
    const rightAfter = screen.getByTestId("assistant-status").textContent;
    act(() => {
      vi.advanceTimersByTime(12_000);
    });

    expect([rightAfter, screen.getByTestId("assistant-status").textContent]).toEqual([
      "Thinking...",
      "Thinking, 12s",
    ]);
    vi.useRealTimers();
  });

  it("shows no Thinking... line while a work line runs or the reply streams", () => {
    const running: WorkLine = { ...NARROWED, status: "running", result: null };
    const turns = [
      [lookup("call_add", "apply_operations"), group("work-lines-call_add", [running])],
      [text("Here are the genes")],
    ];

    const shown = turns.map((content) => {
      const view = render(<Thread content={content} running status="streaming" />);
      const status = screen.queryAllByTestId("assistant-status").length;
      view.unmount();
      return status;
    });

    expect(shown).toEqual([0, 0]);
  });

  it("shows Thinking... in the gap before any part arrives", () => {
    render(<Thread content={[]} running status="streaming" />);

    expect(screen.getByTestId("assistant-status").textContent).toBe("Thinking...");
  });

  it("draws nothing for a finished thought with no text", () => {
    render(<Thread content={[thought(""), text("Here")]} />);

    expect(order()).toEqual(["Here"]);
  });

  it("keeps only the most recent settled thought expanded while running and collapses all when finished", async () => {
    const firstTurn = [
      thought(PLANNED),
      lookup("call_types", "get_record_types"),
      group("work-lines-call_types", [readLine("Read the record types", "call_types")]),
    ];
    const view = render(<Thread content={firstTurn} running status="streaming" />);
    const firstToggle = screen.getByRole("button", {
      name: /Building a strategy for records/,
    });
    expect(firstToggle.getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByTestId("thinking-body")).toHaveTextContent(
      "I need the record types first.",
    );

    const secondTurn = [
      ...firstTurn,
      thought(SEARCHED_FOR),
      lookup("call_find", "search_for_searches"),
      group("work-lines-call_find", [readLine("Ran a search lookup", "call_find")]),
    ];
    view.rerender(<Thread content={secondTurn} running status="streaming" />);
    const secondToggle = screen.getByRole("button", {
      name: /Searching for gene patterns/,
    });
    expect(firstToggle.getAttribute("aria-expanded")).toBe("false");
    expect(secondToggle.getAttribute("aria-expanded")).toBe("true");
    const bodies = screen.getAllByTestId("thinking-body");
    expect(bodies).toHaveLength(1);
    expect(bodies[0]).toHaveTextContent("An ortholog pattern search fits.");

    view.rerender(
      <Thread
        content={[...secondTurn, text("Here are the genes")]}
        running={false}
        status="ready"
      />,
    );
    await userEvent.click(screen.getByTestId("activity-trace-toggle"));
    expect(
      screen
        .getByRole("button", { name: /Searching for gene patterns/ })
        .getAttribute("aria-expanded"),
    ).toBe("false");
    expect(screen.queryAllByTestId("thinking-body")).toHaveLength(0);
  });
});
