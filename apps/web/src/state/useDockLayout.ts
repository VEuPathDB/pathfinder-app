import { createContext, useContext } from "react";
import { useWindowSize } from "usehooks-ts";

import { dockLayout, type DockInput, type DockLayout } from "@/lib/layout/dock";

import {
  useLeftSidebarStore,
  useRightRailStore,
  useSideOrderStore,
} from "./useRightRailStore";

export const LeftSidebarDrawn = createContext(false);

export function useLeftSidebarDrawn(): boolean {
  return useContext(LeftSidebarDrawn);
}

export function useDockLayout(): DockLayout {
  const { width: viewport } = useWindowSize({ initializeWithValue: false });
  const leftDrawn = useLeftSidebarDrawn();
  const leftOpen = !useLeftSidebarStore((s) => s.collapsed);
  const leftWidth = useLeftSidebarStore((s) => s.width);
  const rightOpen = useRightRailStore((s) => s.openPanel) !== null;
  const rightWidth = useRightRailStore((s) => s.rightWidth);
  const lastOpened = useSideOrderStore((s) => s.lastOpened);
  if (viewport === undefined) return { leftFloats: false, rightFloats: false };
  return dockLayout({
    viewport,
    leftDrawn,
    leftOpen,
    leftWidth,
    rightOpen,
    rightWidth,
    lastOpened,
  });
}

export function useLeftFloats(): boolean {
  const { width: viewport } = useWindowSize({ initializeWithValue: false });
  const leftDrawn = useLeftSidebarDrawn();
  const leftOpen = !useLeftSidebarStore((s) => s.collapsed);
  const leftWidth = useLeftSidebarStore((s) => s.width);
  const rightOpen = useRightRailStore((s) => s.openPanel) !== null;
  const rightWidth = useRightRailStore((s) => s.rightWidth);
  const lastOpened = useSideOrderStore((s) => s.lastOpened);
  if (viewport === undefined) return false;
  return dockLayout({
    viewport,
    leftDrawn,
    leftOpen,
    leftWidth,
    rightOpen,
    rightWidth,
    lastOpened,
  }).leftFloats;
}

export function useRightFloats(): boolean {
  const { width: viewport } = useWindowSize({ initializeWithValue: false });
  const leftDrawn = useLeftSidebarDrawn();
  const leftOpen = !useLeftSidebarStore((s) => s.collapsed);
  const leftWidth = useLeftSidebarStore((s) => s.width);
  const rightOpen = useRightRailStore((s) => s.openPanel) !== null;
  const rightWidth = useRightRailStore((s) => s.rightWidth);
  const lastOpened = useSideOrderStore((s) => s.lastOpened);
  if (viewport === undefined) return false;
  return dockLayout({
    viewport,
    leftDrawn,
    leftOpen,
    leftWidth,
    rightOpen,
    rightWidth,
    lastOpened,
  }).rightFloats;
}

function storedInput(viewport: number, leftDrawn: boolean): DockInput {
  const left = useLeftSidebarStore.getState();
  const right = useRightRailStore.getState();
  return {
    viewport,
    leftDrawn,
    leftOpen: !left.collapsed,
    leftWidth: left.width,
    rightOpen: right.openPanel !== null,
    rightWidth: right.rightWidth,
    lastOpened: useSideOrderStore.getState().lastOpened,
  };
}

export function dockLayoutAt(viewport: number, leftDrawn: boolean): DockLayout {
  return dockLayout(storedInput(viewport, leftDrawn));
}

export function currentDockLayout(leftDrawn: boolean): DockLayout {
  return dockLayoutAt(window.innerWidth, leftDrawn);
}

export function railMayOpenItself(leftDrawn: boolean): boolean {
  if (typeof window === "undefined") return false;
  return !dockLayout({
    ...storedInput(window.innerWidth, leftDrawn),
    leftOpen: false,
    rightOpen: true,
    lastOpened: "right",
  }).rightFloats;
}
