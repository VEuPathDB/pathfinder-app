"use client";

import {
  CircleHelp,
  PanelLeftOpen,
  Settings,
  ShieldCheck,
  SquarePen,
} from "lucide-react";
import { AnimatePresence, MotionConfig, motion } from "motion/react";
import Link from "next/link";
import { Fragment, useId } from "react";
import { createPortal } from "react-dom";
import { useMediaQuery } from "usehooks-ts";

import { Button, buttonVariants } from "@/components/ui/button";
import { DisplaySizeControl } from "@/features/settings/components/DisplaySizeControl";
import { PHONE_QUERY } from "@/lib/layout/viewport";
import { useEntrance } from "@/lib/motion";
import { auditsUrl, chatRoot, helpUrl } from "@/lib/routes";
import { cn } from "@/lib/utils/cn";
import { usePhoneBarStore } from "@/state/usePhoneBarStore";
import { useLeftSidebarStore } from "@/state/useRightRailStore";
import { useSessionStore } from "@/state/useSessionStore";
import { useSettingsModalStore } from "@/state/useSettingsModalStore";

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
  const quietIcon = !onPhone && panel.iconOnly;
  return (
    <Button
      variant="ghost"
      size={onPhone ? "icon" : quietIcon ? "icon-sm" : "sm"}
      onClick={panel.toggle}
      aria-label={`${panel.open ? "Close" : "Open"} ${panel.label}`}
      aria-pressed={panel.open}
      aria-describedby={showDot ? dotId : undefined}
      {...(quietIcon && { title: panel.label })}
      className={cn(
        "relative transition-colors active:scale-[0.98]",
        onPhone
          ? "size-11 shrink-0"
          : quietIcon
            ? "text-muted-foreground hover:text-foreground"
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
      <Icon
        className={cn("relative", quietIcon ? "h-4 w-4" : "size-3.5")}
        aria-hidden
      />
      {!onPhone && !quietIcon && <span className="relative">{panel.label}</span>}
      <AnimatePresence>
        {showDot && (
          <motion.span
            key="dot"
            id={dotId}
            {...dot}
            animate={{ scale: 1, opacity: 1 }}
            className={cn(
              "absolute size-1.5 rounded-full bg-primary",
              onPhone
                ? "right-1.5 top-1.5"
                : quietIcon
                  ? "right-1 top-1"
                  : "right-1 top-0.5",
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
  const leftCollapsed = useLeftSidebarStore((s) => s.collapsed);
  const toggleLeft = useLeftSidebarStore((s) => s.toggle);
  const offersAudits = useSessionStore((s) => s.offersAudits);
  const openSettings = useSettingsModalStore((s) => s.open);
  const onPhone = useMediaQuery(PHONE_QUERY);
  const showCollapsedDesktopControls = showHeader && leftCollapsed && !onPhone;
  const showDesktopUtilities = showHeader && !onPhone;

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
        <div className="flex min-w-0 items-center gap-1.5">
          {showCollapsedDesktopControls && (
            <>
              <Button
                type="button"
                variant="ghost"
                size="icon-sm"
                onClick={toggleLeft}
                data-testid="sidebar-open-button"
                aria-label="Open conversation sidebar"
                title="Open conversation sidebar"
                className="text-muted-foreground hover:text-foreground"
              >
                <PanelLeftOpen className="h-4 w-4" />
              </Button>
              <Link
                href={chatRoot()}
                data-testid="conversations-new-button"
                aria-label="New conversation"
                title="New conversation"
                className={cn(
                  buttonVariants({ variant: "ghost", size: "icon-sm" }),
                  "text-muted-foreground hover:text-foreground",
                )}
              >
                <SquarePen className="h-4 w-4" aria-hidden />
              </Link>
            </>
          )}
          {showHeader && title != null && title !== "" ? (
            <h1 className="min-w-0 truncate text-sm font-medium text-foreground">
              {title}
            </h1>
          ) : (
            !showCollapsedDesktopControls && <span aria-hidden />
          )}
        </div>
        <div
          className={cn(
            "ml-auto flex items-center gap-1.5",
            phoneSlot !== null && "max-sm:hidden",
          )}
        >
          {showDesktopUtilities && (
            <div className="flex items-center gap-1">
              <DisplaySizeControl side="bottom" align="end" />
              {offersAudits && (
                <Link
                  href={auditsUrl()}
                  aria-label="Audits"
                  title="Audits"
                  className={cn(
                    buttonVariants({ variant: "ghost", size: "icon-sm" }),
                    "text-muted-foreground hover:text-foreground",
                  )}
                >
                  <ShieldCheck className="h-4 w-4" aria-hidden />
                </Link>
              )}
              <Link
                href={helpUrl()}
                aria-label="Help"
                title="Help"
                className={cn(
                  buttonVariants({ variant: "ghost", size: "icon-sm" }),
                  "text-muted-foreground hover:text-foreground",
                )}
              >
                <CircleHelp className="h-4 w-4" aria-hidden />
              </Link>
              <Button
                type="button"
                variant="ghost"
                size="icon-sm"
                onClick={() => openSettings()}
                aria-label="Settings"
                title="Settings"
                data-testid="settings-button"
                className="text-muted-foreground hover:text-foreground"
              >
                <Settings className="h-4 w-4" aria-hidden />
              </Button>
            </div>
          )}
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
