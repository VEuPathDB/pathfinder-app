"use client";

import { AnimatePresence, MotionConfig, motion } from "motion/react";
import { useState } from "react";

import { NarrowBackdrop } from "@/lib/components/NarrowBackdrop";
import { useEntrance } from "@/lib/motion";
import { cn } from "@/lib/utils/cn";
import {
  railMayOpenItself,
  useLeftSidebarDrawn,
  useRightFloats,
} from "@/state/useDockLayout";
import { useRightRailStore } from "@/state/useRightRailStore";

import { useChatHelpers } from "../runtime/chatHelpersContext";
import { shouldAutoOpenRail } from "./autoOpenRail";
import { EdaPanel } from "./EdaPanel";
import { NotesPanel } from "./NotesPanel";
import type { RailSource } from "./railSource";
import { StrategyPanel } from "./StrategyPanel";
import { useRightRailResize } from "./useRightRailResize";

const PANEL_TRANSITION = { type: "spring", stiffness: 380, damping: 36 } as const;

export function RightRail({ source }: { source: RailSource }) {
  const openPanel = useRightRailStore((s) => s.openPanel);
  const effectivePanel =
    openPanel === "notes" && source.owner === null ? null : openPanel;
  const closePanel = useRightRailStore((s) => s.closePanel);
  const autoOpenedConversation = useRightRailStore((s) => s.autoOpenedConversation);
  const autoOpen = useRightRailStore((s) => s.autoOpen);
  const rightFloats = useRightFloats();
  const leftDrawn = useLeftSidebarDrawn();
  const chat = useChatHelpers();
  const isStreaming = chat.status === "submitted" || chat.status === "streaming";
  const { anchorRef, rightWidth, isDragging, startDragging } = useRightRailResize();

  const [autoOpenChecked, setAutoOpenChecked] = useState<string | null>(null);
  const panelEntrance = useEntrance({
    initial: { width: 0, opacity: 0 },
    exit: { width: 0, opacity: 0 },
    transition: isDragging ? { duration: 0 } : PANEL_TRANSITION,
  });
  const bodyEntrance = useEntrance({
    initial: { opacity: 0, y: 4 },
    exit: { opacity: 0, y: -4 },
    transition: { duration: 0.15 },
  });
  if (
    shouldAutoOpenRail({
      hasCommittedStrategy: (source.strategy?.steps.length ?? 0) > 0,
      isSharedView: source.owner === null,
      conversationId: source.key,
      autoOpenedConversation,
      autoOpenChecked,
    }) &&
    railMayOpenItself(leftDrawn)
  ) {
    setAutoOpenChecked(source.key);
    queueMicrotask(() => autoOpen(source.key, "strategy"));
  }

  return (
    <MotionConfig reducedMotion="user">
      <div ref={anchorRef} aria-hidden className="hidden" />
      {effectivePanel != null && rightFloats && (
        <NarrowBackdrop
          label="Close panel"
          onClose={() => closePanel()}
          className="inset-x-0"
        />
      )}
      {effectivePanel != null && !rightFloats && (
        <div
          role="separator"
          aria-orientation="vertical"
          aria-label="Resize panel"
          onMouseDown={startDragging}
          className="group relative flex w-px shrink-0 cursor-col-resize items-center justify-center bg-border transition-colors after:absolute after:inset-y-0 after:-left-1.5 after:w-3 after:content-[''] hover:bg-primary/40"
        >
          <span
            aria-hidden
            className="pointer-events-none z-10 h-10 w-1 rounded-full bg-border/80 transition-colors group-hover:bg-primary/60"
          />
        </div>
      )}
      <AnimatePresence initial={false}>
        {effectivePanel != null && (
          <motion.div
            key="rail-panel"
            data-testid="rail-panel"
            {...panelEntrance}
            animate={{ width: rightWidth, opacity: 1 }}
            className={cn(
              "h-full shrink-0 overflow-hidden bg-background",
              rightFloats &&
                "absolute inset-y-0 right-0 z-40 max-w-[calc(100%-3rem)] border-l border-border shadow-xl",
            )}
          >
            <div
              style={{ width: rightWidth }}
              className={cn("h-full", rightFloats && "w-full!")}
            >
              <AnimatePresence mode="wait" initial={false}>
                <motion.div
                  key={effectivePanel}
                  {...bodyEntrance}
                  animate={{ opacity: 1, y: 0 }}
                  className="h-full"
                >
                  {effectivePanel === "strategy" && (
                    <StrategyPanel
                      source={source}
                      messages={chat.messages}
                      isStreaming={isStreaming}
                    />
                  )}
                  {effectivePanel === "notes" && (
                    <NotesPanel
                      source={source}
                      messages={chat.messages}
                      isStreaming={isStreaming}
                    />
                  )}
                  {effectivePanel === "study" && <EdaPanel source={source} />}
                </motion.div>
              </AnimatePresence>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </MotionConfig>
  );
}
