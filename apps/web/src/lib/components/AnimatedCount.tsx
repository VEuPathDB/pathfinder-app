"use client";

import NumberFlow, { useIsSupported } from "@number-flow/react";

import { usePrefersReducedMotion } from "@/lib/motion";

interface AnimatedCountProps {
  value: number;
  className?: string;
}

export function AnimatedCount({ value, className }: AnimatedCountProps) {
  const reduced = usePrefersReducedMotion();
  const supported = useIsSupported();
  if (reduced || !supported) {
    return (
      <span data-testid="animated-count" className={className}>
        {value.toLocaleString()}
      </span>
    );
  }
  return (
    <NumberFlow data-testid="animated-count" value={value} className={className} />
  );
}
