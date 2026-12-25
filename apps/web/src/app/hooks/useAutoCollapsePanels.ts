import { useRef, useState } from "react";
import { useEventListener, useIsomorphicLayoutEffect } from "usehooks-ts";

import {
  currentDockLayout,
  dockLayoutAt,
  useLeftSidebarDrawn,
} from "@/state/useDockLayout";
import { useLeftSidebarStore, useRightRailStore } from "@/state/useRightRailStore";

export function useAutoCollapsePanels(pathname: string): void {
  const setCollapsed = useLeftSidebarStore((s) => s.setCollapsed);
  const closePanel = useRightRailStore((s) => s.closePanel);
  const leftDrawn = useLeftSidebarDrawn();
  const leftDrawnRef = useRef(leftDrawn);
  const [mountWidth] = useState(() =>
    typeof window === "undefined" ? null : window.innerWidth,
  );
  const lastWidth = useRef<number | null>(mountWidth);

  useIsomorphicLayoutEffect(() => {
    leftDrawnRef.current = leftDrawn;
  }, [leftDrawn]);

  useIsomorphicLayoutEffect(() => {
    const { leftFloats, rightFloats } = currentDockLayout(leftDrawnRef.current);
    if (leftFloats) setCollapsed(true, { restoreParked: false });
    if (rightFloats) closePanel({ restoreParked: false });
  }, [pathname, setCollapsed, closePanel]);

  function closeNewlyFloatingPanels(): void {
    const before = lastWidth.current;
    const width = window.innerWidth;
    lastWidth.current = width;
    if (before === null || before === width) return;
    const was = dockLayoutAt(before, leftDrawn);
    const now = dockLayoutAt(width, leftDrawn);
    if (now.leftFloats && !was.leftFloats) setCollapsed(true, { restoreParked: false });
    if (now.rightFloats && !was.rightFloats) closePanel({ restoreParked: false });
  }

  useEventListener("resize", closeNewlyFloatingPanels);
}
