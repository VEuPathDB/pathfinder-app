"use client";

import { AnimatePresence, MotionConfig, motion } from "motion/react";
import { Fragment, useId } from "react";
import { createPortal } from "react-dom";

import { Button } from "@/components/ui/button";
import { useEntrance } from "@/lib/motion";
import { cn } from "@/lib/utils/cn";
import { usePhoneBarStore } from "@/state/usePhoneBarStore";

import { ShareButton } from "../share/ShareButton";
import type { RailSource } from "./railSource";
import { useRailPanels, type RailPanelButton } from "./useRailPanels";

const HIGHLIGHT = { type: "spring", stiffness: 520, damping: 40 } as const;

function PanelButton({ panel, onPhone }: { panel: RailPanelButton; onPhone: boolean }) {
  const highlight = useEntrance({
    initial: { opacity: 0 },
    exit: { opacity: 0 },
    transition: HIGHLIGHT,
  });
  const dot = useEntrance({
    initial: { scale: 0, opacity: 0 },
    exit: { scale: 0, opacity: 0 },
    transition: { type: "spring", stiffness: 500, damping: 24 },
  });
  const Icon = panel.icon;
  const dotId = useId();
  const showDot = panel.hasUpdate && !panel.open;
  return (
    <Button
      variant="ghost"
      size={onPhone ? "icon" : "sm"}
      onClick={panel.toggle}
      aria-label={`${panel.open ? "Close" : "Open"} ${panel.label}`}
      aria-pressed={panel.open}
      aria-describedby={showDot ? dotId : undefined}
      className={cn(
        "relative transition-colors active:scale-[0.98]",
        onPhone
          ? "size-11 shrink-0"
          : "h-7 gap-1.5 rounded-md border border-border/70 bg-background px-2.5 text-xs text-muted-foreground hover:bg-muted hover:text-foreground",
        panel.open && "text-primary hover:bg-transparent hover:text-primary",
      )}
    >
      {panel.open && (
        <motion.span
          layoutId={`rail-active-${onPhone ? "phone" : "pill"}`}
          {...highlight}
          animate={{ opacity: 1 }}
          aria-hidden
          className={cn(
            "absolute inset-0 bg-primary/15",
            onPhone ? "rounded-md" : "rounded-md",
          )}
        />
      )}
      <Icon className="relative size-3.5" aria-hidden />
      {!onPhone && <span className="relative">{panel.label}</span>}
      <AnimatePresence>
        {showDot && (
          <motion.span
            key="dot"
            id={dotId}
            {...dot}
            animate={{ scale: 1, opacity: 1 }}
            className={cn(
              "absolute size-1.5 rounded-full bg-primary",
              onPhone ? "right-1.5 top-1.5" : "right-1 top-0.5",
            )}
          >
            <span className="sr-only">{panel.label} has updates</span>
          </motion.span>
        )}
      </AnimatePresence>
    </Button>
  );
}

export function RailToggle({
  source,
  title = null,
  showHeader = true,
}: {
  source: RailSource;
  title?: string | null;
  showHeader?: boolean;
}) {
  const panels = useRailPanels(source);
  const visiblePanels = panels.filter((panel) => !panel.open);
  const owner = source.owner;
  const phoneSlot = usePhoneBarStore((s) => s.slot);
  return (
    <MotionConfig reducedMotion="user">
      <header
        data-testid="thread-header"
        className={cn(
          "flex shrink-0 items-center justify-between gap-3 bg-card px-4",
          showHeader ? "h-11 border-b border-border/70" : "pt-2 pb-1",
          phoneSlot !== null && "max-sm:hidden",
        )}
      >
        {showHeader && title != null && title !== "" ? (
          <h1 className="min-w-0 truncate text-sm font-medium text-foreground">
            {title}
          </h1>
        ) : (
          <span aria-hidden />
        )}
        <div
          className={cn(
            "ml-auto flex items-center gap-1.5",
            phoneSlot !== null && "max-sm:hidden",
          )}
        >
          {owner !== null && (
            <ShareButton conversationId={owner.conversationId} onPhone={false} />
          )}
          <div
            role="toolbar"
            aria-label="Side panels"
            className="flex items-center gap-1 empty:hidden"
          >
            {visiblePanels.map((panel) => (
              <PanelButton key={panel.id} panel={panel} onPhone={false} />
            ))}
          </div>
        </div>
      </header>
      {phoneSlot !== null &&
        createPortal(
          <>
            {panels.map((panel) => (
              <Fragment key={panel.id}>
                <PanelButton panel={panel} onPhone />
              </Fragment>
            ))}
            {owner !== null && (
              <ShareButton conversationId={owner.conversationId} onPhone />
            )}
          </>,
          phoneSlot,
        )}
    </MotionConfig>
  );
}
