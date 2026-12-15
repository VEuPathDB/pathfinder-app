"use client";

/**
 * Curved-ribbon icon for WDK transform steps (orthologs, synteny, etc.),
 * inspired by `TransformIcon.tsx` in VEuPathDB/web-monorepo.
 */
export function TransformIcon({ width = 16 }: { width?: number }) {
  const height = Math.round((width * 2) / 3);
  return (
    <svg width={width} height={height} viewBox="0 0 24 16" aria-hidden="true">
      <path
        d="M 2 2 H 15 C 20 8, 20 8, 15 14 H 2 C 7 8, 7 8, 2 2 Z"
        fill="hsl(var(--kind-transform) / 0.25)"
        stroke="hsl(var(--kind-transform))"
        strokeWidth="1.5"
        strokeLinejoin="round"
      />
    </svg>
  );
}
