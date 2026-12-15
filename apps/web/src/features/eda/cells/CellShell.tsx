"use client";

import type { ReactNode } from "react";

export interface CellShellProps {
  title: string;
  subtitle: string | null;
  testId: string;
  action?: ReactNode;
  children: ReactNode;
}

export function CellShell({
  title,
  subtitle,
  testId,
  action,
  children,
}: CellShellProps) {
  return (
    <section
      data-testid={testId}
      className="overflow-hidden rounded-md border border-border/60 bg-background"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border/50 bg-muted/40 px-3.5 py-2">
        <div className="flex min-w-0 flex-wrap items-baseline gap-2">
          <h2 className="shrink-0 text-xs font-medium uppercase tracking-wide text-foreground">
            {title}
          </h2>
          {subtitle !== null ? (
            <p className="min-w-0 truncate text-xs text-foreground/75">{subtitle}</p>
          ) : null}
        </div>
        {action ?? null}
      </div>
      <div className="p-3.5">{children}</div>
    </section>
  );
}
