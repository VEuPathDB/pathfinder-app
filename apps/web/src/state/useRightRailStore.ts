import { z } from "zod";
import type { StrategyChange } from "@strategist/shared";

import {
  MAX_RIGHT_PANEL_WIDTH_PX,
  MIN_RIGHT_PANEL_WIDTH_PX,
  RIGHT_PANEL_WIDTH_PX,
  SIDEBAR_WIDTH_PX,
  type Side,
} from "@/lib/layout/dock";

import { createPersistedStore, createStore } from "./middleware";

export type ParkedSide = { side: "left" } | { side: "right"; panel: RightRailPanel };

interface SideOrderState {
  lastOpened: Side | null;
  parkedSide: ParkedSide | null;
  markOpened: (side: Side) => void;
  setParkedSide: (parked: ParkedSide | null) => void;
}

export const useSideOrderStore = createStore<SideOrderState>(
  "SideOrderStore",
  (set) => ({
    lastOpened: null,
    parkedSide: null,
    markOpened: (side) => set({ lastOpened: side }),
    setParkedSide: (parkedSide) => set({ parkedSide }),
  }),
);

const markOpened = (side: Side): void => useSideOrderStore.getState().markOpened(side);
const setParkedSide = (parked: ParkedSide | null): void =>
  useSideOrderStore.getState().setParkedSide(parked);

export const RIGHT_RAIL_PANELS = ["strategy", "study"] as const;

export type RightRailPanel = (typeof RIGHT_RAIL_PANELS)[number];

const SUCCESSORS: Record<string, RightRailPanel> = {
  strategy: "strategy",
  review: "strategy",
  study: "study",
  ledger: "strategy",
  tasks: "strategy",
  memories: "strategy",
  scratchpad: "strategy",
  eda: "study",
};

export function retiredPanel(id: unknown): RightRailPanel | null {
  return typeof id === "string" ? (SUCCESSORS[id] ?? null) : null;
}

interface LastSeen {
  strategyStepCount: number;
  strategyActivityCount: number;
  studyCount: number;
}

const DEFAULT_LAST_SEEN: LastSeen = {
  strategyStepCount: 0,
  strategyActivityCount: 0,
  studyCount: 0,
};

/** Markers for every conversation the rail has shown, keyed by conversation id. */
type LastSeenByConversation = Record<string, LastSeen>;

/** What the rail showed for one conversation, defaulting to a fresh thread. */
export function lastSeenFor(
  lastSeen: LastSeenByConversation,
  conversationId: string,
): LastSeen {
  return lastSeen[conversationId] ?? DEFAULT_LAST_SEEN;
}

const COUNT = z.number().catch(0);

const STORED = z.object({
  openPanel: z.unknown(),
  lastSeen: z
    .record(
      z.string(),
      z.object({
        strategyStepCount: COUNT,
        strategyActivityCount: COUNT,
        studyCount: COUNT,
      }),
    )
    .catch({}),
  autoOpenedConversation: z.string().nullable().catch(null),
});

export interface PreviewRevision {
  conversationId: string;
  change: StrategyChange;
}

interface RightRailState {
  openPanel: RightRailPanel | null;
  rightWidth: number;
  lastSeen: LastSeenByConversation;
  autoOpenedConversation: string | null;
  previewRevision: PreviewRevision | null;

  openPanelId: (
    conversationId: string,
    panel: RightRailPanel,
    markers: Partial<LastSeen>,
  ) => void;
  togglePanel: (
    conversationId: string,
    panel: RightRailPanel,
    markers: Partial<LastSeen>,
  ) => void;
  closePanel: (options?: { restoreParked?: boolean }) => void;
  setRightWidth: (width: number) => void;
  autoOpen: (conversationId: string, panel: RightRailPanel) => void;
  setPreviewRevision: (conversationId: string, change: StrategyChange) => void;
  clearPreviewRevision: () => void;
}

function parkLeftBeforeOpeningRight(): void {
  if (!useLeftSidebarStore.getState().collapsed) {
    setParkedSide({ side: "left" });
    useLeftSidebarStore.setState({ collapsed: true });
    return;
  }
  setParkedSide(null);
}

function finishClosingRight(restoreParked: boolean): void {
  const parked = useSideOrderStore.getState().parkedSide;
  setParkedSide(null);
  if (restoreParked && parked?.side === "left") {
    markOpened("left");
    useLeftSidebarStore.setState({ collapsed: false });
  }
}

function withMarkers(
  lastSeen: LastSeenByConversation,
  conversationId: string,
  markers: Partial<LastSeen>,
): LastSeenByConversation {
  return {
    ...lastSeen,
    [conversationId]: { ...lastSeenFor(lastSeen, conversationId), ...markers },
  };
}

export const useRightRailStore = createPersistedStore<RightRailState>(
  "RightRailStore",
  (set, get) => ({
    openPanel: null,
    rightWidth: RIGHT_PANEL_WIDTH_PX,
    lastSeen: {},
    autoOpenedConversation: null,
    previewRevision: null,

    openPanelId: (conversationId, panel, markers) => {
      if (get().openPanel === null) parkLeftBeforeOpeningRight();
      markOpened("right");
      set((s) => ({
        openPanel: panel,
        ...(panel === "strategy" ? { autoOpenedConversation: conversationId } : {}),
        lastSeen: withMarkers(s.lastSeen, conversationId, markers),
      }));
    },

    togglePanel: (conversationId, panel, markers) => {
      const current = get().openPanel;
      if (current === panel) {
        set({ openPanel: null, previewRevision: null });
        finishClosingRight(true);
        return;
      }
      if (current === null) parkLeftBeforeOpeningRight();
      markOpened("right");
      set((s) => ({
        openPanel: panel,
        lastSeen: withMarkers(s.lastSeen, conversationId, markers),
      }));
    },

    closePanel: (options) => {
      const restore = options?.restoreParked !== false;
      if (get().openPanel === null) {
        if (!restore) setParkedSide(null);
        return;
      }
      set({ openPanel: null, previewRevision: null });
      finishClosingRight(restore);
    },

    setRightWidth: (width) =>
      set({
        rightWidth: Math.min(
          Math.max(width, MIN_RIGHT_PANEL_WIDTH_PX),
          MAX_RIGHT_PANEL_WIDTH_PX,
        ),
      }),

    autoOpen: (conversationId, panel) => {
      if (get().autoOpenedConversation === conversationId) return;
      if (get().openPanel === null) {
        parkLeftBeforeOpeningRight();
        markOpened("right");
      }
      set((s) => ({
        autoOpenedConversation: conversationId,
        openPanel: s.openPanel ?? panel,
      }));
    },

    setPreviewRevision: (conversationId, change) =>
      set({ previewRevision: { conversationId, change } }),

    clearPreviewRevision: () => set({ previewRevision: null }),
  }),
  {
    name: "strategist-right-rail",
    partialize: (s) => ({
      openPanel: s.openPanel,
      lastSeen: s.lastSeen,
      autoOpenedConversation: s.autoOpenedConversation,
    }),
    merge: (stored, current) => {
      const parsed = STORED.safeParse(stored);
      if (!parsed.success) return current;
      const openPanel = retiredPanel(parsed.data.openPanel);
      if (openPanel !== null) {
        queueMicrotask(() => {
          useLeftSidebarStore.setState({ collapsed: true });
        });
      }
      return {
        ...current,
        openPanel,
        lastSeen: parsed.data.lastSeen,
        autoOpenedConversation: parsed.data.autoOpenedConversation,
      };
    },
  },
);

interface LeftSidebarState {
  collapsed: boolean;
  width: number;
  toggle: () => void;
  setCollapsed: (value: boolean, options?: { restoreParked?: boolean }) => void;
  setWidth: (width: number) => void;
}

function parkRightBeforeOpeningLeft(): void {
  const openPanel = useRightRailStore.getState().openPanel;
  if (openPanel !== null) {
    setParkedSide({ side: "right", panel: openPanel });
    useRightRailStore.setState({ openPanel: null, previewRevision: null });
    return;
  }
  setParkedSide(null);
}

function finishClosingLeft(restoreParked: boolean): void {
  const parked = useSideOrderStore.getState().parkedSide;
  setParkedSide(null);
  if (restoreParked && parked?.side === "right") {
    markOpened("right");
    useRightRailStore.setState({ openPanel: parked.panel });
  }
}

export const useLeftSidebarStore = createPersistedStore<LeftSidebarState>(
  "LeftSidebarStore",
  (set, get) => ({
    collapsed: false,
    width: SIDEBAR_WIDTH_PX,
    toggle: () => {
      const nextCollapsed = !get().collapsed;
      if (!nextCollapsed) {
        parkRightBeforeOpeningLeft();
        markOpened("left");
        set({ collapsed: false });
        return;
      }
      set({ collapsed: true });
      finishClosingLeft(true);
    },
    setCollapsed: (value, options) => {
      const restore = options?.restoreParked !== false;
      if (get().collapsed === value) {
        if (value && !restore) setParkedSide(null);
        return;
      }
      if (!value) {
        parkRightBeforeOpeningLeft();
        markOpened("left");
        set({ collapsed: false });
        return;
      }
      set({ collapsed: true });
      finishClosingLeft(restore);
    },
    setWidth: (width) => set({ width }),
  }),
  {
    name: "strategist-left-sidebar",
    partialize: (s) => ({ collapsed: s.collapsed }),
    merge: (stored, current) => {
      const record =
        typeof stored === "object" && stored !== null
          ? (stored as Partial<LeftSidebarState>)
          : {};
      const collapsed =
        useRightRailStore.getState().openPanel !== null
          ? true
          : typeof record.collapsed === "boolean"
            ? record.collapsed
            : current.collapsed;
      return { ...current, collapsed };
    },
  },
);
