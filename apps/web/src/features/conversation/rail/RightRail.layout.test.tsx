/**
 * @vitest-environment jsdom
 */
import type { Strategy } from "@strategist/shared";
import type { UIMessage } from "ai";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  usePathname: () => "/conversation/conv-1",
}));

import { LeftSidebarDrawn } from "@/state/useDockLayout";
import { usePhoneBarStore } from "@/state/usePhoneBarStore";
import {
  useLeftSidebarStore,
  useRightRailStore,
  useSideOrderStore,
} from "@/state/useRightRailStore";
import { ChatHelpersProvider, type ChatHelpers } from "../runtime/chatHelpersContext";
import { RailToggle } from "./RailToggle";
import { RightRail } from "./RightRail";
import { railSourceFixture } from "./railSourceFixture";
import { useOwnerRailSource } from "./useOwnerRailSource";

function makeChat(messages: UIMessage[], id: string): ChatHelpers {
  return {
    id,
    messages,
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

function renderRail(
  conversationId: string,
  messages: UIMessage[],
  strategy: Strategy | null = null,
): void {
  render(
    <ChatHelpersProvider value={makeChat(messages, conversationId)}>
      <OwnerRail conversationId={conversationId} strategy={strategy} />
    </ChatHelpersProvider>,
  );
}

function setViewportWidth(width: number): void {
  window.innerWidth = width;
  window.innerHeight = 900;
}

const TASK_STARTED: UIMessage[] = [
  {
    id: "m1",
    role: "assistant",
    parts: [{ type: "data-draft-snapshot", data: {} }],
  },
];

beforeEach(() => {
  useRightRailStore.setState({
    openPanel: null,
    autoOpenedConversation: null,
    lastSeen: {},
  });
  useLeftSidebarStore.setState({ collapsed: false });
  useSideOrderStore.setState({ lastOpened: null, parkedSide: null });
  setViewportWidth(1440);
});

describe("the rail badge is scoped to the open conversation", () => {
  it("raises no Notes dot on a fresh conversation after another one ran a task", () => {
    renderRail("conv-1", TASK_STARTED);
    expect(
      screen.getByRole("button", { name: "Open Notes" }),
    ).toHaveAccessibleDescription("Notes has updates");

    screen.getByLabelText("Open Notes").click();
    expect(useRightRailStore.getState().lastSeen["conv-1"]?.notesCount).toBe(1);

    cleanup();
    renderRail("conv-2", []);
    expect(screen.queryByText("Notes has updates")).toBe(null);
  });
});

describe("the rail's panel buttons", () => {
  it("offers quiet Notes on owner threads, never Strategy, and Study only with a study", () => {
    renderRail("conv-1", []);
    const rail = screen.getByRole("toolbar", { name: "Side panels" });
    expect(
      within(rail)
        .getAllByRole("button", { name: /^Open / })
        .map((b) => b.getAttribute("aria-label")),
    ).toEqual(["Open Notes"]);
    expect(
      within(rail).getByRole("button", { name: "Open Notes" }),
    ).not.toHaveTextContent("Notes");

    cleanup();
    renderRail("conv-2", [
      { id: "m1", role: "assistant", parts: [{ type: "data-eda.viz", data: {} }] },
    ]);
    expect(
      within(screen.getByRole("toolbar", { name: "Side panels" }))
        .getAllByRole("button", { name: /^Open / })
        .map((b) => b.getAttribute("aria-label")),
    ).toEqual(["Open Notes", "Open Study"]);
  });

  it("offers Strategy and hides Notes on shared read-only views", () => {
    const sharedSource = railSourceFixture({ owner: null, strategy: null });
    useRightRailStore.setState({ openPanel: "notes" });
    render(
      <ChatHelpersProvider value={makeChat([], "shared-1")}>
        <RailToggle source={sharedSource} showHeader={false} />
        <RightRail source={sharedSource} />
      </ChatHelpersProvider>,
    );
    expect(
      within(screen.getByRole("toolbar", { name: "Side panels" }))
        .getAllByRole("button", { name: /^Open / })
        .map((b) => b.getAttribute("aria-label")),
    ).toEqual(["Open Strategy"]);
    expect(screen.queryByTestId("rail-panel")).toBeNull();
  });
});

describe("the rail panel floats over the thread when the chat would drop below 600px", () => {
  it("floats as a drawer with a backdrop that closes it", async () => {
    setViewportWidth(940);
    useLeftSidebarStore.setState({ collapsed: true });
    useRightRailStore.setState({ openPanel: "strategy" });
    renderRail("conv-1", []);
    expect(screen.getByTestId("rail-panel")).toHaveClass("absolute");

    await userEvent.click(screen.getByRole("button", { name: "Close panel" }));

    expect(useRightRailStore.getState().openPanel).toBe(null);
  });

  it("floats at 1200px beside an open sidebar", () => {
    setViewportWidth(1200);
    useRightRailStore.setState({ openPanel: "strategy" });
    renderRail("conv-1", []);
    expect(screen.getByTestId("rail-panel")).toHaveClass("absolute");
  });

  it("stays beside the chat when the chat keeps 600px", () => {
    setViewportWidth(1440);
    useLeftSidebarStore.setState({ collapsed: true });
    useRightRailStore.setState({ openPanel: "strategy" });
    renderRail("conv-1", []);
    expect(screen.getByTestId("rail-panel").className.split(" ")).not.toContain(
      "absolute",
    );
    expect(screen.queryByRole("button", { name: "Close panel" })).toBe(null);
  });
});

describe("the rail's buttons on a phone", () => {
  it("draws its panel buttons into the phone bar and hides its own strip there", async () => {
    const slot = document.createElement("div");
    document.body.appendChild(slot);
    usePhoneBarStore.setState({ slot });
    renderRail("conv-1", []);

    expect(
      screen.getByRole("toolbar", { name: "Side panels" }).parentElement,
    ).toHaveClass("max-sm:hidden");
    await userEvent.click(within(slot).getByRole("button", { name: "Open Notes" }));

    expect(useRightRailStore.getState().openPanel).toBe("notes");
    usePhoneBarStore.setState({ slot: null });
    slot.remove();
  });
});

function OwnerRail({
  conversationId,
  strategy,
}: {
  conversationId: string;
  strategy: Strategy | null;
}) {
  return (
    <LeftSidebarDrawn value>
      <OwnerRailPanels conversationId={conversationId} strategy={strategy} />
    </LeftSidebarDrawn>
  );
}

function OwnerRailPanels({
  conversationId,
  strategy,
}: {
  conversationId: string;
  strategy: Strategy | null;
}) {
  const source = useOwnerRailSource({
    conversationId,
    strategy,
    siteId: "plasmodb",
  });
  return (
    <>
      <RailToggle source={source} />
      <RightRail source={source} />
    </>
  );
}

describe("RailToggle desktop utility controls", () => {
  it("shows Open sidebar and New conversation only when collapsed, and keeps Display size, Help, and Settings in the top right", () => {
    setViewportWidth(1280);
    useLeftSidebarStore.setState({ collapsed: false });
    renderRail("conv-1", []);

    const header = screen.getByTestId("thread-header");
    expect(within(header).queryByTestId("sidebar-open-button")).toBeNull();
    expect(within(header).getByRole("button", { name: "Display size" })).toBeVisible();
    expect(within(header).getByRole("link", { name: "Help" })).toBeVisible();
    expect(within(header).getByRole("button", { name: "Settings" })).toBeVisible();

    cleanup();
    useLeftSidebarStore.setState({ collapsed: true });
    renderRail("conv-1", []);

    const collapsedHeader = screen.getByTestId("thread-header");
    expect(within(collapsedHeader).getByTestId("sidebar-open-button")).toBeVisible();
    expect(
      within(collapsedHeader).getByTestId("conversations-new-button"),
    ).toBeVisible();
    expect(
      within(collapsedHeader).getByRole("button", { name: "Display size" }),
    ).toBeVisible();
    expect(within(collapsedHeader).getByRole("link", { name: "Help" })).toBeVisible();
    expect(
      within(collapsedHeader).getByRole("button", { name: "Settings" }),
    ).toBeVisible();

    useLeftSidebarStore.setState({ collapsed: false });
  });
});

describe("RightRail auto-open", () => {
  const COMMITTED_STRATEGY: Strategy = {
    id: "conv-1",
    name: "Signal peptide",
    siteId: "plasmodb",
    recordType: "transcript",
    rootStepId: "s-1",
    isSaved: false,
    wdkUrl: null,
    wdkStrategyId: null,
    createdAt: "2026-11-23T00:00:00Z",
    updatedAt: "2026-11-23T00:00:00Z",
    steps: [
      {
        id: "s-1",
        kind: "search",
        displayName: "Predicted Signal Peptide",
        searchName: "GenesWithSignalPeptide",
        recordType: "transcript",
        parameters: {},
        isFiltered: false,
        estimatedSize: 479,
        wdkStepId: null,
      },
    ],
  };

  it("stays closed on a conversation with messages and a draft when no strategy is committed", async () => {
    setViewportWidth(1440);
    renderRail("conv-1", [
      { id: "u1", role: "user", parts: [{ type: "text", text: "Find genes" }] },
      {
        id: "a1",
        role: "assistant",
        parts: [{ type: "data-draft-snapshot", data: {} }],
      },
    ]);

    await Promise.resolve();
    expect(useRightRailStore.getState().openPanel).toBe(null);
    expect(screen.queryByTestId("rail-panel")).toBe(null);
  });

  it("stays closed on owner threads even when a committed strategy exists, leaving strategy to the bottom drawer", async () => {
    setViewportWidth(1440);
    renderRail("conv-1", [], COMMITTED_STRATEGY);

    await Promise.resolve();
    expect(useRightRailStore.getState().openPanel).toBe(null);
    expect(screen.queryByTestId("rail-panel")).toBe(null);
  });
});
