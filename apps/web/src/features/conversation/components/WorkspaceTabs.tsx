"use client";

import { Dna, MessageSquare, Table2 } from "lucide-react";
import type { ReactElement } from "react";

import { cn } from "@/lib/utils/cn";

export type WorkspaceTab = "conversation" | "results" | "genome";

const TABS: readonly {
  id: WorkspaceTab;
  label: string;
  Icon: typeof MessageSquare;
}[] = [
  { id: "conversation", label: "Conversation", Icon: MessageSquare },
  { id: "results", label: "Gene results", Icon: Table2 },
  { id: "genome", label: "Genome view", Icon: Dna },
];

export function WorkspaceTabs({
  activeTab,
  onChange,
  activeStepLabel,
}: {
  activeTab: WorkspaceTab;
  onChange: (tab: WorkspaceTab) => void;
  activeStepLabel?: string | null;
}): ReactElement {
  return (
    <div className="flex shrink-0 items-center gap-2 border-b border-border/70 bg-card px-4 pr-36 max-[900px]:pr-4">
      <nav
        role="tablist"
        aria-label="Workspace view"
        className="flex items-center gap-1"
      >
        {TABS.map(({ id, label, Icon }) => {
          const active = activeTab === id;
          return (
            <button
              key={id}
              type="button"
              role="tab"
              data-testid={`workspace-tab-${id}`}
              aria-selected={active}
              onClick={() => onChange(id)}
              className={cn(
                "relative inline-flex items-center gap-1.5 px-3 py-2.5 text-sm font-medium whitespace-nowrap transition-colors",
                active ? "text-primary" : "text-muted-foreground hover:text-foreground",
              )}
            >
              <Icon className="size-4 shrink-0" aria-hidden />
              <span>{label}</span>
              {active && (
                <span
                  aria-hidden
                  className="absolute right-2 bottom-0 left-2 h-0.5 rounded-full bg-primary"
                />
              )}
            </button>
          );
        })}
      </nav>
      {activeStepLabel != null && activeStepLabel !== "" && (
        <span
          data-testid="workspace-active-step"
          className="ml-auto hidden max-w-60 truncate rounded-full bg-muted px-2.5 py-0.5 text-xs text-foreground/80 sm:inline-block"
          title={activeStepLabel}
        >
          {activeStepLabel}
        </span>
      )}
    </div>
  );
}
