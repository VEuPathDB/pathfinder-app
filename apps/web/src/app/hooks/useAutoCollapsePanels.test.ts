/**
 * @vitest-environment jsdom
 */
import { renderHook } from "@testing-library/react";
import { createElement, type ReactNode } from "react";

import { LeftSidebarDrawn } from "@/state/useDockLayout";
import { act } from "react";
import { beforeEach, describe, expect, it } from "vitest";

import { useAutoCollapsePanels } from "./useAutoCollapsePanels";
import { useLeftSidebarStore, useRightRailStore } from "@/state/useRightRailStore";

const CONVERSATION = "c1";

function setViewport(width: number): void {
  window.innerWidth = width;
}

function openBothPanels(): void {
  useLeftSidebarStore.setState({ collapsed: false });
  useRightRailStore.setState({ openPanel: "strategy" });
}

beforeEach(() => {
  setViewport(1400);
  openBothPanels();
});

function inShell({ children }: { children: ReactNode }) {
  return createElement(LeftSidebarDrawn, { value: true }, children);
}

describe("useAutoCollapsePanels", () => {
  it("closes the left sidebar and the right rail on a narrow viewport", () => {
    setViewport(820);

    renderHook(() => useAutoCollapsePanels("/conversation/c1"), { wrapper: inShell });

    expect(useLeftSidebarStore.getState().collapsed).toBe(true);
    expect(useRightRailStore.getState().openPanel).toBeNull();
  });

  it("keeps both open on a wide viewport", () => {
    renderHook(() => useAutoCollapsePanels("/conversation/c1"), { wrapper: inShell });

    expect(useLeftSidebarStore.getState().collapsed).toBe(false);
    expect(useRightRailStore.getState().openPanel).toBe("strategy");
  });

  it("closes both when the window narrows after mount", () => {
    renderHook(() => useAutoCollapsePanels("/conversation/c1"), { wrapper: inShell });
    expect(useRightRailStore.getState().openPanel).toBe("strategy");

    setViewport(700);
    act(() => {
      window.dispatchEvent(new Event("resize"));
    });

    expect(useLeftSidebarStore.getState().collapsed).toBe(true);
    expect(useRightRailStore.getState().openPanel).toBeNull();
  });

  it("leaves a panel the reader opens on a narrow viewport alone until the next resize", () => {
    setViewport(820);
    renderHook(() => useAutoCollapsePanels("/conversation/c1"), { wrapper: inShell });
    expect(useRightRailStore.getState().openPanel).toBeNull();

    act(() => {
      useRightRailStore
        .getState()
        .openPanelId(CONVERSATION, "strategy", { strategyActivityCount: 2 });
    });

    expect(useRightRailStore.getState().openPanel).toBe("strategy");
  });

  it("closes both drawers when a narrow window moves to another page", async () => {
    setViewport(390);
    const view = renderHook((path: string) => useAutoCollapsePanels(path), {
      wrapper: inShell,
      initialProps: "/conversation/c1",
    });
    act(openBothPanels);

    await act(async () => {
      view.rerender("/conversation/c2");
    });

    expect(useLeftSidebarStore.getState().collapsed).toBe(true);
    expect(useRightRailStore.getState().openPanel).toBeNull();
  });

  it("keeps a drawer the reader opened through a resize that leaves it floating", () => {
    setViewport(940);
    useLeftSidebarStore.setState({ collapsed: true });
    useRightRailStore.setState({ openPanel: null });
    renderHook(() => useAutoCollapsePanels("/conversation/c1"), { wrapper: inShell });
    act(() => {
      useRightRailStore.getState().openPanelId(CONVERSATION, "strategy", {});
    });

    setViewport(920);
    act(() => {
      window.dispatchEvent(new Event("resize"));
    });

    expect(useRightRailStore.getState().openPanel).toBe("strategy");
  });

  it("closes a docked rail that a narrowing window turns into a drawer", () => {
    useLeftSidebarStore.setState({ collapsed: true });
    useRightRailStore.setState({ openPanel: "strategy" });
    renderHook(() => useAutoCollapsePanels("/conversation/c1"), { wrapper: inShell });

    setViewport(940);
    act(() => {
      window.dispatchEvent(new Event("resize"));
    });

    expect(useRightRailStore.getState().openPanel).toBe(null);
  });

  it("closes only the floating rail when a mid-width window moves to another page", async () => {
    setViewport(1200);
    const view = renderHook((path: string) => useAutoCollapsePanels(path), {
      wrapper: inShell,
      initialProps: "/conversation/c1",
    });
    act(openBothPanels);

    await act(async () => {
      view.rerender("/conversation/c2");
    });

    expect([
      useLeftSidebarStore.getState().collapsed,
      useRightRailStore.getState().openPanel,
    ]).toEqual([false, null]);
  });

  it("keeps both open when a wide window moves to another page", async () => {
    const view = renderHook((path: string) => useAutoCollapsePanels(path), {
      wrapper: inShell,
      initialProps: "/conversation/c1",
    });

    await act(async () => {
      view.rerender("/conversation/c2");
    });

    expect(useLeftSidebarStore.getState().collapsed).toBe(false);
    expect(useRightRailStore.getState().openPanel).toBe("strategy");
  });
});
