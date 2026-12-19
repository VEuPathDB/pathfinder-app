"use client";

import type { SiteResponse } from "@strategist/shared";
import { Fragment, type ReactElement } from "react";

import { WarningSignIcon } from "@/lib/components/WarningSignIcon";
import { siteGeneUrl } from "@/lib/sites/siteAppUrl";

import type { ReferenceGeneMeta } from "./workLineDetailsSchemas";

function formatGeneLabel(geneId: string, meta: ReferenceGeneMeta | undefined): string {
  return meta?.name != null && meta.name !== "" ? `${meta.name} (${geneId})` : geneId;
}

function GeneRefList({
  prefix,
  geneIds,
  referenceMeta,
  activeSite,
  className,
  icon,
}: {
  prefix: string;
  geneIds: readonly string[];
  referenceMeta?: ReadonlyMap<string, ReferenceGeneMeta>;
  activeSite?: SiteResponse | null | undefined;
  className: string;
  icon?: ReactElement | null;
}): ReactElement {
  return (
    <span className={className}>
      {icon}
      <span>
        {prefix}
        {geneIds.map((geneId, idx) => {
          const meta = referenceMeta?.get(geneId);
          const label = formatGeneLabel(geneId, meta);
          const url =
            activeSite !== undefined && activeSite !== null
              ? siteGeneUrl(activeSite, geneId)
              : null;
          const title = meta?.role ?? undefined;
          return (
            <Fragment key={geneId}>
              {idx > 0 && ", "}
              {url === null ? (
                <span title={title}>{label}</span>
              ) : (
                <a
                  href={url}
                  target="_blank"
                  rel="noreferrer"
                  title={title}
                  className="underline underline-offset-2 hover:opacity-80"
                >
                  {label}
                </a>
              )}
            </Fragment>
          );
        })}
      </span>
    </span>
  );
}

export function AnchorSummary({
  held,
  notHeld,
  referenceMeta,
  activeSite,
}: {
  held: readonly string[];
  notHeld: readonly string[];
  referenceMeta?: ReadonlyMap<string, ReferenceGeneMeta>;
  activeSite?: SiteResponse | null | undefined;
}): ReactElement | null {
  if (held.length === 0 && notHeld.length === 0) return null;
  const hasRequiredDrop = notHeld.some(
    (id) => referenceMeta?.get(id)?.required === true,
  );
  const warnDrop = held.length === 0 || hasRequiredDrop;
  const dropPrefix = hasRequiredDrop
    ? `Missed required control (${notHeld.length}): `
    : held.length === 0
      ? `Reference genes dropped (${notHeld.length}): `
      : `Missed (${notHeld.length}): `;

  return (
    <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
      {held.length > 0 && (
        <GeneRefList
          prefix={`Included (${held.length}): `}
          geneIds={held}
          {...(referenceMeta !== undefined && { referenceMeta })}
          activeSite={activeSite}
          className="text-success"
        />
      )}
      {notHeld.length > 0 && (
        <GeneRefList
          prefix={dropPrefix}
          geneIds={notHeld}
          {...(referenceMeta !== undefined && { referenceMeta })}
          activeSite={activeSite}
          icon={
            warnDrop ? (
              <WarningSignIcon className="mt-0.5 size-3.5 shrink-0" aria-hidden />
            ) : null
          }
          className={
            warnDrop
              ? "inline-flex items-start gap-1 rounded border border-warning/40 bg-warning/15 px-1.5 py-0.5 text-warning"
              : "inline-flex items-start gap-1 rounded bg-muted/60 px-1.5 py-0.5 text-muted-foreground"
          }
        />
      )}
    </div>
  );
}
