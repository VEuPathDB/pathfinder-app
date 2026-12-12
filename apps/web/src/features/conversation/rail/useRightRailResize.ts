import { useRef, useState } from "react";
import { useEventListener } from "usehooks-ts";

import {
  MAX_RIGHT_PANEL_WIDTH_PX,
  MIN_CHAT_WIDTH_PX,
  MIN_RIGHT_PANEL_WIDTH_PX,
  NAV_RAIL_WIDTH_PX,
  SIDEBAR_SEPARATOR_PX,
} from "@/lib/layout/dock";
import { useLeftSidebarDrawn } from "@/state/useDockLayout";
import { useLeftSidebarStore, useRightRailStore } from "@/state/useRightRailStore";

export function useRightRailResize() {
  const rightWidth = useRightRailStore((s) => s.rightWidth);
  const setRightWidth = useRightRailStore((s) => s.setRightWidth);
  const leftDrawn = useLeftSidebarDrawn();
  const [dragging, setDragging] = useState(false);
  const anchorRef = useRef<HTMLDivElement>(null);

  const handleMove = (event: MouseEvent) => {
    if (!dragging) return;
    const container = anchorRef.current?.parentElement;
    if (!container) return;
    const rect = container.getBoundingClientRect();
    const leftState = useLeftSidebarStore.getState();
    const leftOccupied =
      (leftDrawn ? NAV_RAIL_WIDTH_PX : 0) +
      (leftDrawn && !leftState.collapsed ? leftState.width + SIDEBAR_SEPARATOR_PX : 0);
    const room = rect.width - leftOccupied - SIDEBAR_SEPARATOR_PX - MIN_CHAT_WIDTH_PX;
    const widest = Math.max(
      MIN_RIGHT_PANEL_WIDTH_PX,
      Math.min(MAX_RIGHT_PANEL_WIDTH_PX, room),
    );
    setRightWidth(
      Math.min(Math.max(rect.right - event.clientX, MIN_RIGHT_PANEL_WIDTH_PX), widest),
    );
  };

  const handleUp = () => setDragging(false);

  useEventListener("mousemove", handleMove);
  useEventListener("mouseup", handleUp);

  return {
    anchorRef,
    rightWidth,
    isDragging: dragging,
    startDragging: () => setDragging(true),
  };
}
