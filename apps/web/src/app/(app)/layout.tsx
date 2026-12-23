"use client";

import { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { CircleHelp, PanelLeftOpen, Settings, ShieldCheck } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useMediaQuery } from "usehooks-ts";

import { AppShellError } from "@/app/components/AppShellError";
import { ConversationElsewhereNotice } from "@/app/components/ConversationElsewhereNotice";
import { FrameLocationReporter } from "@/app/components/FrameLocationReporter";
import { LoadingScreen } from "@/app/components/LoadingScreen";
import { PhoneBar } from "@/app/components/PhoneBar";
import { QueryErrorToasts } from "@/app/components/QueryErrorToasts";
import { SetupRequiredScreen } from "@/app/components/SetupRequiredScreen";
import { SiteAvailabilityGate } from "@/app/components/SiteAvailabilityGate";
import { SystemReadyGate } from "@/app/components/SystemReadyGate";
import { VeupathdbSignInGate } from "@/app/components/VeupathdbSignInGate";
import { useAutoCollapsePanels } from "@/app/hooks/useAutoCollapsePanels";
import { useCurrentSite } from "@/app/hooks/useCurrentSite";
import { useModalState } from "@/app/hooks/useModalState";
import { useSidebarResize } from "@/app/hooks/useSidebarResize";
import { useSiteAccess } from "@/app/hooks/useSiteAccess";
import { useSitePages } from "@/app/hooks/useSitePages";
import { useSystemConfig } from "@/app/hooks/useSystemConfig";
import { useWebsitePage } from "@/app/hooks/useWebsitePage";
import { Button, buttonVariants } from "@/components/ui/button";
import { DataNotice } from "@/features/help/DataNotice";
import { DisplaySizeControl } from "@/features/settings/components/DisplaySizeControl";
import { SettingsPage } from "@/features/settings/components/SettingsPage";
import { ConversationSidebar } from "@/features/sidebar/components/ConversationSidebar";
import { useSiteTheme } from "@/lib/sites/useSiteTheme";
import { QueryBoundary } from "@/lib/components/QueryBoundary";
import { useEntrance } from "@/lib/motion";
import { NarrowBackdrop } from "@/lib/components/NarrowBackdrop";
import { PHONE_QUERY } from "@/lib/layout/viewport";
import { auditsUrl, conversationIdFromPath, helpUrl, isChatPath } from "@/lib/routes";
import { cn } from "@/lib/utils/cn";
import { LeftSidebarDrawn, useDockLayout } from "@/state/useDockLayout";
import { useLeftSidebarStore } from "@/state/useRightRailStore";
import { useSessionStore } from "@/state/useSessionStore";

export default function AppShellLayout({ children }: { children: React.ReactNode }) {
  return (
    <SystemReadyGate>
      <FrameLocationReporter />
      <QueryBoundary loadingFallback={<LoadingScreen />} ErrorFallback={AppShellError}>
        <LeftSidebarDrawn value>
          <AppShellInner>{children}</AppShellInner>
        </LeftSidebarDrawn>
      </QueryBoundary>
    </SystemReadyGate>
  );
}

function AppShellInner({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const conversationId = conversationIdFromPath(pathname);
  const { siteId: selectedSite, conversationSite, offersAudits } = useCurrentSite();
  const elsewhereSite = conversationSite !== selectedSite ? conversationSite : null;

  // Mirror the resolved site and audit visibility into the session store, where
  // readers outside the route read them without extra queries.
  const [syncedShell, setSyncedShell] = useState<{
    siteId: string;
    offersAudits: boolean;
  } | null>(null);
  if (
    syncedShell?.siteId !== selectedSite ||
    syncedShell.offersAudits !== offersAudits
  ) {
    setSyncedShell({ siteId: selectedSite, offersAudits });
    queueMicrotask(() => {
      useSessionStore.setState({ selectedSite, offersAudits });
    });
  }

  const access = useSiteAccess(selectedSite);
  useSiteTheme(selectedSite);
  const { setupRequired, retry: retryConfig } = useSystemConfig();
  useWebsitePage(useSitePages().pageUrl);

  const { layoutRef, sidebarWidth, isDragging, startDragging } = useSidebarResize();
  const leftCollapsed = useLeftSidebarStore((s) => s.collapsed);
  const toggleLeft = useLeftSidebarStore((s) => s.toggle);
  useAutoCollapsePanels(pathname);
  const { leftFloats } = useDockLayout();
  const modals = useModalState();
  const onPhone = useMediaQuery(PHONE_QUERY);
  const sidebarEntrance = useEntrance({
    initial: { width: 0, opacity: 0 },
    exit: { width: 0, opacity: 0 },
    transition: isDragging
      ? { duration: 0 }
      : { type: "spring", stiffness: 380, damping: 36 },
  });

  if (setupRequired) return <SetupRequiredScreen onRetry={retryConfig} />;
  if (access.kind === "pending") return <LoadingScreen />;

  // A site Strategist cannot reach cannot authenticate anyone, so the notice
  // takes the sign-in prompt's place.
  const siteDown = access.kind === "down";
  const showsElsewhere = elsewhereSite !== null && conversationId !== null;
  const forcedSignIn = access.kind === "up" && !access.signedIn;
  const signInGate = siteDown ? null : <VeupathdbSignInGate forced={forcedSignIn} />;

  if (forcedSignIn) {
    return (
      <>
        <QueryErrorToasts />
        {signInGate}
      </>
    );
  }
  const showShellDesktopHeader =
    !onPhone &&
    (!isChatPath(pathname) ||
      pathname.endsWith("/study") ||
      siteDown ||
      showsElsewhere);

  return (
    <div className="flex h-full flex-col bg-background text-foreground">
      <QueryErrorToasts />
      {signInGate}

      <div ref={layoutRef} className="relative flex min-h-0 flex-1 overflow-hidden">
        <AnimatePresence initial={false}>
          {!leftCollapsed && (
            <motion.div
              key="sidebar-expanded"
              {...sidebarEntrance}
              animate={{ width: sidebarWidth, opacity: 1 }}
              className={cn(
                "h-full shrink-0 overflow-hidden bg-sidebar",
                leftFloats &&
                  "absolute inset-y-0 left-0 z-40 max-w-[calc(100%-3rem)] border-r border-border shadow-xl",
              )}
            >
              <div
                style={{ width: sidebarWidth }}
                className={cn("h-full", leftFloats && "w-full!")}
              >
                <ConversationSidebar siteId={selectedSite} onCollapse={toggleLeft} />
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {!leftCollapsed && leftFloats && (
          <NarrowBackdrop
            label="Close conversations"
            onClose={toggleLeft}
            className="left-0 right-0"
          />
        )}

        {!leftCollapsed && !leftFloats && (
          <div
            role="separator"
            aria-orientation="vertical"
            aria-label="Resize sidebar"
            onMouseDown={startDragging}
            className="group relative flex w-px shrink-0 cursor-col-resize items-center justify-center bg-border transition-colors after:absolute after:inset-y-0 after:-left-1.5 after:w-3 after:content-[''] hover:bg-primary/40"
          >
            <span
              aria-hidden
              className="pointer-events-none z-10 h-10 w-1 rounded-full bg-border/80 transition-colors group-hover:bg-primary/60"
            />
          </div>
        )}

        <div className="flex min-h-0 min-w-0 flex-1 flex-col">
          {showShellDesktopHeader && (
            <header
              data-testid="collapsed-shell-header"
              className="flex h-11 shrink-0 items-center justify-between gap-3 border-b border-border/70 bg-card px-4"
            >
              {leftCollapsed ? (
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
              ) : (
                <span aria-hidden />
              )}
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
                  onClick={() => modals.openSettings()}
                  aria-label="Settings"
                  title="Settings"
                  data-testid="settings-button"
                  className="text-muted-foreground hover:text-foreground"
                >
                  <Settings className="h-4 w-4" aria-hidden />
                </Button>
              </div>
            </header>
          )}
          <SiteAvailabilityGate siteId={selectedSite} down={siteDown}>
            {showsElsewhere ? (
              <ConversationElsewhereNotice
                siteId={elsewhereSite}
                conversationId={conversationId}
              />
            ) : (
              children
            )}
          </SiteAvailabilityGate>
        </div>
      </div>

      {onPhone && <PhoneBar onOpenSettings={() => modals.openSettings()} />}

      <SettingsPage
        open={modals.showSettings}
        onClose={modals.closeSettings}
        siteId={selectedSite}
        tab={modals.settingsTab}
        onTabChange={modals.setSettingsTab}
      />

      <DataNotice />
    </div>
  );
}
