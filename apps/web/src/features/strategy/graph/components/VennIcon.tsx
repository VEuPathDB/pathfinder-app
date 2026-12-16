"use client";

import { combineOpEnum } from "@strategist/shared";

/**
 * High-contrast VEuPathDB-aligned Boolean Venn icons. Selected regions fill at
 * 100% `--success` (switching to Okabe-Ito blue when colorblind mode is active)
 * over opaque `--card` backing and distinct `--foreground` outlines.
 */
export function VennIcon({
  operator,
  width = 24,
}: {
  operator: string;
  width?: number;
}) {
  const stroke = "hsl(var(--foreground) / 0.85)";
  const unselected = "hsl(var(--muted-foreground) / 0.35)";
  const highlight = "hsl(var(--success))";
  const bg = "hsl(var(--card))";

  // Standard venn: centers (14,12) and (22,12), r=8.
  // Intersection points are (18, 12 +- sqrt(64-16)) = (18, 12 +- 6.9282).
  const overlapPath = "M18 5.0718 A8 8 0 0 1 18 18.9282 A8 8 0 0 1 18 5.0718 Z";

  return (
    <svg
      width={width}
      height={Math.round((width * 2) / 3)}
      viewBox="0 0 36 24"
      aria-hidden="true"
    >
      {/* Opaque card backing prevents background bleed under semi-transparent fills */}
      {operator === combineOpEnum.COLOCATE ? (
        <>
          <circle cx="12" cy="12" r="7" fill={bg} />
          <circle cx="24" cy="12" r="7" fill={bg} />
        </>
      ) : (
        <>
          <circle cx="14" cy="12" r="8" fill={bg} />
          <circle cx="22" cy="12" r="8" fill={bg} />
        </>
      )}

      {/* Selected vs unselected region fills */}
      {operator === combineOpEnum.UNION && (
        <>
          <circle cx="14" cy="12" r="8" fill={highlight} />
          <circle cx="22" cy="12" r="8" fill={highlight} />
        </>
      )}
      {operator === combineOpEnum.INTERSECT && (
        <>
          <circle cx="14" cy="12" r="8" fill={unselected} />
          <circle cx="22" cy="12" r="8" fill={unselected} />
          <path d={overlapPath} fill={bg} />
          <path d={overlapPath} fill={highlight} />
        </>
      )}
      {operator === combineOpEnum.LONLY && (
        <>
          <circle cx="22" cy="12" r="8" fill={unselected} />
          <circle cx="14" cy="12" r="8" fill={bg} />
          <circle cx="14" cy="12" r="8" fill={highlight} />
        </>
      )}
      {operator === combineOpEnum.RONLY && (
        <>
          <circle cx="14" cy="12" r="8" fill={unselected} />
          <circle cx="22" cy="12" r="8" fill={bg} />
          <circle cx="22" cy="12" r="8" fill={highlight} />
        </>
      )}
      {operator === combineOpEnum.MINUS && (
        <>
          <circle cx="14" cy="12" r="8" fill={highlight} />
          <circle cx="22" cy="12" r="8" fill={bg} />
          <circle cx="22" cy="12" r="8" fill={unselected} />
        </>
      )}
      {operator === combineOpEnum.RMINUS && (
        <>
          <circle cx="22" cy="12" r="8" fill={highlight} />
          <circle cx="14" cy="12" r="8" fill={bg} />
          <circle cx="14" cy="12" r="8" fill={unselected} />
        </>
      )}
      {operator === combineOpEnum.COLOCATE && (
        <>
          <circle cx="12" cy="12" r="7" fill={highlight} fillOpacity="0.45" />
          <circle cx="24" cy="12" r="7" fill={highlight} fillOpacity="0.45" />
          <path d="M16 12H20" stroke={stroke} strokeWidth="2" strokeLinecap="round" />
          <path
            d="M16 12l1.4-1.4M16 12l1.4 1.4"
            stroke={stroke}
            strokeWidth="1.6"
            strokeLinecap="round"
          />
          <path
            d="M20 12l-1.4-1.4M20 12l-1.4 1.4"
            stroke={stroke}
            strokeWidth="1.6"
            strokeLinecap="round"
          />
        </>
      )}

      {/* High-contrast outlines */}
      {operator === combineOpEnum.COLOCATE ? (
        <>
          <circle cx="12" cy="12" r="7" fill="none" stroke={stroke} strokeWidth="1.6" />
          <circle cx="24" cy="12" r="7" fill="none" stroke={stroke} strokeWidth="1.6" />
        </>
      ) : (
        <>
          <circle cx="14" cy="12" r="8" fill="none" stroke={stroke} strokeWidth="1.6" />
          <circle cx="22" cy="12" r="8" fill="none" stroke={stroke} strokeWidth="1.6" />
        </>
      )}
    </svg>
  );
}
