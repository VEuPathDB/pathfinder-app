"use client";

import type { ReactNode } from "react";

import { cn } from "@/lib/utils/cn";

interface RailSectionProps {
  title?: string;
  meta?: ReactNode;
  className?: string;
  children: ReactNode;
}

export function RailSection({ title, meta, className, children }: RailSectionProps) {
  return (
    <section
      className={cn(
        "flex flex-col gap-2.5 border-b border-border px-4 py-4",
        className,
      )}
    >
      {title !== undefined && (
        <div className="flex items-baseline justify-between gap-2">
          <h3 className="text-sm font-semibold text-foreground">{title}</h3>
          {meta !== undefined && (
            <span className="text-xs text-muted-foreground">{meta}</span>
          )}
        </div>
      )}
      {children}
    </section>
  );
}
