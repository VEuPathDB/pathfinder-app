"use client";

import type { WdkStrategyListItem } from "@strategist/shared/generated/types/WdkStrategyListItem";
import { AlertTriangle, Bookmark } from "lucide-react";

import { toUserMessage } from "@/lib/api/errors";
import { cn } from "@/lib/utils/cn";
import { countNoun } from "@/lib/utils/countNoun";
import { formatSidebarTime } from "@/lib/utils/formatRelativeTime";

const RECORD_TYPE_LABELS: Record<string, string> = {
  transcript: "Genes",
  gene: "Genes",
  organism: "Organisms",
  compound: "Compounds",
  sequence: "Sequences",
  est: "ESTs",
  snp: "SNPs",
  popset: "Popset isolates",
  pathway: "Pathways",
};

export function humanizeRecordType(raw: string | null | undefined): string {
  if (raw == null || raw.trim() === "") return "";
  const head = raw.trim().split(".")[0] ?? "";
  const stem = head
    .replace(/RecordClasses?$/i, "")
    .replace(/([a-z])([A-Z])/g, "$1 $2")
    .trim()
    .toLowerCase();
  const known = RECORD_TYPE_LABELS[stem];
  if (known !== undefined) return known;
  return stem === "" ? "" : stem.charAt(0).toUpperCase() + stem.slice(1);
}

export function strategyDisplayTitle(item: WdkStrategyListItem): {
  title: string;
  subtitle: string;
  usedFirstStepAsTitle: boolean;
} {
  const firstStep = (item.nameOfFirstStep ?? "").trim();
  const desc = (item.description ?? "").trim();
  const rawName = item.name.trim();
  const isUnnamed =
    rawName === "" || rawName.toLowerCase() === "unnamed search strategy";

  if (isUnnamed && firstStep !== "") {
    return {
      title: firstStep,
      subtitle: desc,
      usedFirstStepAsTitle: true,
    };
  }
  return {
    title: rawName || firstStep || `Strategy ${item.wdkStrategyId}`,
    subtitle: desc !== "" ? desc : firstStep !== "" ? `Starts with ${firstStep}` : "",
    usedFirstStepAsTitle: false,
  };
}

export function matchesStrategyFilter(
  item: WdkStrategyListItem,
  filter: string,
  savedOnly: boolean,
): boolean {
  if (savedOnly && item.isSaved !== true) return false;
  const wanted = filter.trim().toLowerCase();
  if (wanted === "") return true;
  return [item.name, item.nameOfFirstStep ?? "", item.description ?? ""].some((field) =>
    field.toLowerCase().includes(wanted),
  );
}

interface StrategyPickerListProps {
  site: string;
  isPending: boolean;
  error: unknown;
  offered: WdkStrategyListItem[];
  totalCount: number;
  pickedId: number | null;
  onPick: (wdkStrategyId: number) => void;
  onOpenNow: (wdkStrategyId: number) => void;
}

export function StrategyPickerList({
  site,
  isPending,
  error,
  offered,
  totalCount,
  pickedId,
  onPick,
  onOpenNow,
}: StrategyPickerListProps) {
  if (error != null) {
    return (
      <RowNotice>
        Your {site} strategies could not be read: {toUserMessage(error)}
      </RowNotice>
    );
  }
  if (isPending) {
    return <RowNotice>Loading your {site} strategies...</RowNotice>;
  }
  if (offered.length === 0) {
    return (
      <RowNotice>
        {totalCount === 0
          ? `No strategies on ${site} yet.`
          : "No strategies match that filter."}
      </RowNotice>
    );
  }
  return (
    <ul className="w-full min-w-0 divide-y divide-border/70">
      {offered.map((item) => {
        const display = strategyDisplayTitle(item);
        const recordLabel = humanizeRecordType(item.recordType);
        const stepCount = item.stepCount ?? 0;
        const modified =
          item.lastModified == null ? "" : formatSidebarTime(item.lastModified);
        const selected = pickedId === item.wdkStrategyId;
        return (
          <li key={item.wdkStrategyId} className="min-w-0">
            <button
              type="button"
              onClick={() => onPick(item.wdkStrategyId)}
              onDoubleClick={() => onOpenNow(item.wdkStrategyId)}
              aria-pressed={selected}
              className={cn(
                "flex w-full min-w-0 flex-col gap-1 px-3.5 py-2.5 text-left transition-colors hover:bg-muted/50",
                selected && "bg-primary/8 ring-1 ring-inset ring-primary/40",
              )}
              data-testid={`open-wdk-strategy-pick-${item.wdkStrategyId}`}
            >
              <div className="flex w-full min-w-0 items-start justify-between gap-2">
                <span className="min-w-0 flex-1 truncate text-sm font-medium text-foreground">
                  {display.title}
                </span>
                <div className="flex shrink-0 items-center gap-1.5">
                  {item.isSaved === true && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-primary/10 px-2 py-0.5 text-xs font-medium text-primary">
                      <Bookmark className="size-3" aria-hidden />
                      Saved
                    </span>
                  )}
                  {item.isValid === false && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-warning/15 px-2 py-0.5 text-xs font-medium text-warning">
                      <AlertTriangle className="size-3" aria-hidden />
                      Invalid
                    </span>
                  )}
                  {typeof item.estimatedSize === "number" && (
                    <span className="rounded-full bg-muted px-2 py-0.5 text-xs font-medium text-foreground tabular-nums">
                      {`${item.estimatedSize.toLocaleString()} ${item.estimatedSize === 1 ? "result" : "results"}`}
                    </span>
                  )}
                </div>
              </div>
              <div className="flex w-full min-w-0 items-center justify-between gap-3 text-xs text-muted-foreground">
                <span className="min-w-0 flex-1 truncate">
                  {display.subtitle !== ""
                    ? display.subtitle
                    : display.usedFirstStepAsTitle
                      ? "Unnamed strategy"
                      : ""}
                </span>
                <span className="shrink-0 whitespace-nowrap tabular-nums">
                  {[
                    recordLabel,
                    stepCount > 0
                      ? `${stepCount.toLocaleString()} ${countNoun("strategy step", stepCount)}`
                      : "",
                    modified,
                  ]
                    .filter((part) => part !== "")
                    .join(" · ")}
                </span>
              </div>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

function RowNotice({ children }: { children: React.ReactNode }) {
  return (
    <p className="px-4 py-8 text-center text-sm text-muted-foreground">{children}</p>
  );
}
