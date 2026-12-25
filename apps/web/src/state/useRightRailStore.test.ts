// @vitest-environment jsdom
import { beforeEach, describe, expect, it } from "vitest";

import {
  RIGHT_RAIL_PANELS,
  lastSeenFor,
  retiredPanel,
  useRightRailStore,
  useLeftSidebarStore,
  useSideOrderStore,
} from "./useRightRailStore";

beforeEach(() => {
  useRightRailStore.setState({
    openPanel: null,
    autoOpenedConversation: null,
    lastSeen: {},
  });
  useLeftSidebarStore.setState({ collapsed: false });
  useSideOrderStore.setState({ lastOpened: null, parkedSide: null });
});

describe("RIGHT_RAIL_PANELS", () => {
  it("carries strategy and study", () => {
    expect(RIGHT_RAIL_PANELS).toEqual(["strategy", "study"]);
  });
});

describe("retiredPanel", () => {
  it("maps a retired panel id", () => {
    expect(
      [
        "review",
        "ledger",
        "tasks",
        "memories",
        "scratchpad",
        "eda",
        "strategy",
        "bogus",
        3,
      ].map(retiredPanel),
    ).toEqual([
      "strategy",
      "strategy",
      "strategy",
      "strategy",
      "strategy",
      "study",
      "strategy",
      null,
      null,
    ]);
  });

  it("hydrates a stored retired panel and legacy lastSeen counts", async () => {
    window.localStorage.setItem(
      useRightRailStore.persist.getOptions().name ?? "",
      JSON.stringify({
        state: {
          openPanel: "review",
          lastSeen: {
            c0: { strategyStepCount: 2, reviewCount: 5, studyCount: 1 },
          },
        },
        version: 0,
      }),
    );

    await useRightRailStore.persist.rehydrate();

    expect(useRightRailStore.getState().openPanel).toBe("strategy");
    expect(lastSeenFor(useRightRailStore.getState().lastSeen, "c0")).toEqual({
      strategyStepCount: 2,
      strategyActivityCount: 0,
      studyCount: 1,
    });
    await new Promise<void>((resolve) => queueMicrotask(resolve));
    expect(useLeftSidebarStore.getState().collapsed).toBe(true);
  });
});

describe("useRightRailStore", () => {
  it("openPanelId opens a panel and merges last-seen markers for that conversation", () => {
    useRightRailStore
      .getState()
      .openPanelId("c1", "strategy", { strategyStepCount: 4 });
    const s = useRightRailStore.getState();
    expect(s.openPanel).toBe("strategy");
    expect(lastSeenFor(s.lastSeen, "c1").strategyStepCount).toBe(4);
    expect(lastSeenFor(s.lastSeen, "c1").strategyActivityCount).toBe(0);
  });

  it("keeps one conversation's markers out of another's", () => {
    useRightRailStore
      .getState()
      .openPanelId("c1", "strategy", { strategyActivityCount: 3 });
    const seen = useRightRailStore.getState().lastSeen;
    expect(lastSeenFor(seen, "c1").strategyActivityCount).toBe(3);
    expect(lastSeenFor(seen, "c2").strategyActivityCount).toBe(0);
  });

  it("openPanelId records the study marker so the dot clears", () => {
    useRightRailStore.getState().openPanelId("c1", "study", { studyCount: 3 });
    const s = useRightRailStore.getState();
    expect(s.openPanel).toBe("study");
    expect(lastSeenFor(s.lastSeen, "c1").studyCount).toBe(3);
  });

  it("togglePanel opens a different panel, closes the same one", () => {
    const s = useRightRailStore.getState();
    s.togglePanel("c1", "strategy", { strategyActivityCount: 1 });
    expect(useRightRailStore.getState().openPanel).toBe("strategy");
    expect(
      lastSeenFor(useRightRailStore.getState().lastSeen, "c1").strategyActivityCount,
    ).toBe(1);

    s.togglePanel("c1", "strategy", { strategyActivityCount: 2 });
    expect(useRightRailStore.getState().openPanel).toBeNull();

    s.togglePanel("c1", "study", {});
    expect(useRightRailStore.getState().openPanel).toBe("study");
  });

  it("closePanel clears the open panel", () => {
    useRightRailStore.getState().openPanelId("c1", "strategy", {});
    useRightRailStore.getState().closePanel();
    expect(useRightRailStore.getState().openPanel).toBe(null);
  });

  it("openPanelId records autoOpenedConversation for strategy so autoOpen does not reopen it", () => {
    useRightRailStore
      .getState()
      .openPanelId("c1", "strategy", { strategyStepCount: 1 });
    expect(useRightRailStore.getState().autoOpenedConversation).toBe("c1");

    useRightRailStore.getState().closePanel();
    useRightRailStore.getState().autoOpen("c1", "strategy");
    expect(useRightRailStore.getState().openPanel).toBeNull();
  });

  it("autoOpen opens strategy once per conversation", () => {
    useRightRailStore.getState().autoOpen("c1", "strategy");
    expect(useRightRailStore.getState().openPanel).toBe("strategy");
    expect(useRightRailStore.getState().autoOpenedConversation).toBe("c1");
  });

  it("autoOpen leaves a panel the researcher already opened", () => {
    useRightRailStore.getState().togglePanel("c1", "study", {});
    useRightRailStore.getState().autoOpen("c1", "strategy");
    expect(useRightRailStore.getState().openPanel).toBe("study");
  });

  it("autoOpen runs again on another conversation", () => {
    useRightRailStore.getState().closePanel();
    useRightRailStore.getState().autoOpen("c2", "strategy");
    expect(useRightRailStore.getState().openPanel).toBe("strategy");
  });
});

describe("the side opened last", () => {
  it("follows whichever side opened most recently", () => {
    useLeftSidebarStore.setState({ collapsed: true });
    useRightRailStore.getState().togglePanel("c1", "strategy", {});
    const afterRight = useSideOrderStore.getState().lastOpened;
    useLeftSidebarStore.getState().toggle();
    const afterLeft = useSideOrderStore.getState().lastOpened;
    useRightRailStore.getState().openPanelId("c1", "study", {});

    expect([afterRight, afterLeft, useSideOrderStore.getState().lastOpened]).toEqual([
      "right",
      "left",
      "right",
    ]);
  });

  it("is not moved by closing a side", () => {
    useRightRailStore.getState().togglePanel("c1", "strategy", {});
    useLeftSidebarStore.getState().setCollapsed(false);
    useRightRailStore.getState().closePanel();

    expect(useSideOrderStore.getState().lastOpened).toBe("left");
  });

  it("closes the opposite panel on open and restores it when closed", () => {
    useLeftSidebarStore.setState({ collapsed: false });

    useRightRailStore.getState().togglePanel("c1", "strategy", {});
    expect(useRightRailStore.getState().openPanel).toBe("strategy");
    expect(useLeftSidebarStore.getState().collapsed).toBe(true);

    // Switching panels on the right keeps left parked.
    useRightRailStore.getState().togglePanel("c1", "study", {});
    expect(useRightRailStore.getState().openPanel).toBe("study");
    expect(useLeftSidebarStore.getState().collapsed).toBe(true);

    // Closing right restores left.
    useRightRailStore.getState().closePanel();
    expect(useRightRailStore.getState().openPanel).toBeNull();
    expect(useLeftSidebarStore.getState().collapsed).toBe(false);

    // Closing right when left was already closed leaves both closed.
    useLeftSidebarStore.setState({ collapsed: true });
    useRightRailStore.getState().togglePanel("c1", "strategy", {});
    useRightRailStore.getState().closePanel();
    expect(useLeftSidebarStore.getState().collapsed).toBe(true);
  });

  it("parks an open right panel when left opens and restores it when left closes", () => {
    useLeftSidebarStore.setState({ collapsed: true });
    useRightRailStore.getState().openPanelId("c1", "study", {});

    useLeftSidebarStore.getState().toggle();
    expect(useLeftSidebarStore.getState().collapsed).toBe(false);
    expect(useRightRailStore.getState().openPanel).toBeNull();

    useLeftSidebarStore.getState().toggle();
    expect(useLeftSidebarStore.getState().collapsed).toBe(true);
    expect(useRightRailStore.getState().openPanel).toBe("study");
  });
});

describe("useLeftSidebarStore", () => {
  it("keeps the sidebar's width", () => {
    useLeftSidebarStore.getState().setWidth(420);
    expect(useLeftSidebarStore.getState().width).toBe(420);
  });

  it("toggles and sets collapsed", () => {
    useLeftSidebarStore.getState().toggle();
    expect(useLeftSidebarStore.getState().collapsed).toBe(true);
    useLeftSidebarStore.getState().setCollapsed(false);
    expect(useLeftSidebarStore.getState().collapsed).toBe(false);
  });
});
