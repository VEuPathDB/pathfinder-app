"use client";

import { CircleHelp, ShieldCheck, Settings } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { Button, buttonVariants } from "@/components/ui/button";
import { auditsUrl, helpUrl } from "@/lib/routes";
import { cn } from "@/lib/utils/cn";

export function SidebarFooter({
  displayControl,
  offersAudits = false,
  onOpenSettings,
}: {
  displayControl?: ReactNode;
  offersAudits?: boolean;
  onOpenSettings: () => void;
}) {
  return (
    <div
      data-testid="sidebar-footer"
      className="mt-auto flex shrink-0 items-center justify-between gap-1 border-t border-border pt-2"
    >
      <div className="flex items-center gap-1">
        {displayControl}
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
      </div>
      <div className="flex items-center gap-1">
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
          onClick={onOpenSettings}
          aria-label="Settings"
          title="Settings"
          data-testid="settings-button"
          className="text-muted-foreground hover:text-foreground"
        >
          <Settings className="h-4 w-4" aria-hidden />
        </Button>
      </div>
    </div>
  );
}
