"use client";

import { CircleDot } from "lucide-react";
import type { ReactElement, ReactNode } from "react";

export function InlinePromptShell({
  badge,
  testId,
  children,
}: {
  badge: string;
  testId: string;
  children: ReactNode;
}): ReactElement {
  return (
    <div data-testid={testId} className="space-y-2.5">
      <div className="flex items-center gap-2">
        <CircleDot className="size-4 shrink-0 text-warning" aria-hidden />
        <span className="inline-flex items-center rounded-md bg-warning/15 px-2 py-0.5 text-xs font-medium text-warning">
          {badge}
        </span>
      </div>
      <div className="space-y-3 rounded-xl border border-border bg-card/80 p-4">
        {children}
      </div>
    </div>
  );
}
