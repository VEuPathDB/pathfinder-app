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
}: {
  activeTab: WorkspaceTab;
  onChange: (tab: WorkspaceTab) => void;
  activeStepLabel?: string | null;
}): ReactElement {
  return (
    <div className="flex shrink-0 items-center justify-center bg-card px-4 py-2">
      <nav
        role="tablist"
        aria-label="Workspace view"
        className="inline-flex items-center gap-0.5 rounded-lg border border-border/70 bg-muted/50 p-0.5"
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
                "inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium whitespace-nowrap transition-all",
                active
                  ? "bg-card text-foreground shadow-2xs"
                  : "text-muted-foreground hover:text-foreground",
              )}
            >
              <Icon className="size-3.5 shrink-0" aria-hidden />
              <span>{label}</span>
            </button>
          );
        })}
      </nav>
    </div>
  );
}
