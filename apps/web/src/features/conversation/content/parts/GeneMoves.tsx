"use client";

import type { GeneMoves, StrategyChange } from "@strategist/shared";
import { use, useState, type ReactElement } from "react";
import { toast } from "sonner";

import { cn } from "@/lib/utils/cn";

import { downloadTextFile } from "../../slash/registryUtils";
import { recordPageOf, VouchedLink, VouchedLinks } from "../vouchedLinks";

type Side = "added" | "dropped";

const COLOR: Record<Side, string> = {
  added: "text-success",
  dropped: "text-destructive",
};

function Listed({
  side,
  label,
  ids,
  revisionId,
}: {
  side: Side;
  label: string;
  ids: readonly string[];
  revisionId: number;
}): ReactElement {
  const [open, setOpen] = useState(false);
  const vouched = use(VouchedLinks);
  const text = ids.join("\n");
  const copy = () => {
    void navigator.clipboard.writeText(text);
    toast.success("Copied the gene ids");
  };
  const download = () => {
    downloadTextFile(`strategy-change-${revisionId}-${side}.txt`, text, "text/plain");
  };
  return (
    <div
      data-testid="gene-moves"
      data-side={side}
      className="group flex flex-col gap-1"
    >
      <div className="flex min-h-6 items-center gap-2">
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
          className={cn(
            "font-mono text-xs underline-offset-2 hover:underline",
            COLOR[side],
          )}
        >
          {label}
        </button>
        <span
          className={cn(
            "flex gap-1 transition-opacity",
            open
              ? "opacity-100"
              : "opacity-0 group-focus-within:opacity-100 group-hover:opacity-100",
          )}
        >
          <button
            type="button"
            aria-label={`Copy the ${label} ids`}
            onClick={copy}
            className="rounded px-1.5 text-xs text-primary hover:bg-primary/10"
          >
            Copy
          </button>
          <button
            type="button"
            aria-label={`Download the ${label} ids`}
            onClick={download}
            className="rounded px-1.5 text-xs text-primary hover:bg-primary/10"
          >
            Download
          </button>
        </span>
      </div>
      {open && (
        <ul
          data-testid="gene-moves-ids"
          className="max-h-40 overflow-y-auto pl-2 font-mono text-[11px] break-all"
        >
          {ids.map((id) => (
            <li key={id}>
              <VouchedLink href={recordPageOf(id, vouched)}>{id}</VouchedLink>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Moved({
  side,
  label,
  moves,
  revisionId,
}: {
  side: Side;
  label: string | null;
  moves: GeneMoves;
  revisionId: number;
}): ReactElement | null {
  if (label === null) return null;
  const ids = moves.ids ?? [];
  if (ids.length === 0) {
    return (
      <span
        data-testid="gene-moves"
        data-side={side}
        className={cn("font-mono text-xs", COLOR[side])}
      >
        {label}
      </span>
    );
  }
  return <Listed side={side} label={label} ids={ids} revisionId={revisionId} />;
}

export function GeneMovesRow({
  change,
}: {
  change: StrategyChange;
}): ReactElement | null {
  const { added, dropped } = change;
  if (added == null || dropped == null) return null;
  if (added.tooLarge || dropped.tooLarge) {
    return (
      <p data-testid="gene-moves-too-large" className="text-xs">
        Too many genes to list
      </p>
    );
  }
  const showDropped = change.countBefore != null || (dropped.count ?? 0) > 0;
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
      <Moved
        side="added"
        label={change.addedText}
        moves={added}
        revisionId={change.revisionId}
      />
      {showDropped && (
        <Moved
          side="dropped"
          label={change.droppedText}
          moves={dropped}
          revisionId={change.revisionId}
        />
      )}
    </div>
  );
}
