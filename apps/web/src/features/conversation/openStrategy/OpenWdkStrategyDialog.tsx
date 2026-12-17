"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import {
  useMutation,
  useQuery,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query";
import { Search } from "lucide-react";
import { toast } from "sonner";

import { siteShortName, type SiteResponse } from "@strategist/shared";
import { openStrategy } from "@strategist/shared/generated/hooks/useOpenStrategy";
import { listAccountStrategiesQueryOptions } from "@strategist/shared/generated/hooks/useListAccountStrategies";
import { listStrategiesQueryOptions } from "@strategist/shared/generated/hooks/useListStrategies";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { toUserMessage } from "@/lib/api/errors";
import { sitesOptions } from "@/lib/api/sites";
import { chatUrl } from "@/lib/routes";
import { siteAppUrl } from "@/lib/sites/siteAppUrl";
import { cn } from "@/lib/utils/cn";
import {
  readWdkStrategyEntry,
  type WdkStrategyEntry,
} from "@/features/conversation/openStrategy/wdkStrategyRef";

import { matchesStrategyFilter, StrategyPickerList } from "./StrategyPickerList";

const NOTICE_ID = "open-wdk-strategy-notice-text";

interface OpenWdkStrategyDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  siteId: string;
}

/** An example link, on the site the researcher works on. */
function exampleLink(sites: SiteResponse[], siteId: string): string {
  const here = sites.find((site) => site.id === siteId);
  if (here === undefined) return "";
  return siteAppUrl(here, "/app/workspace/strategies/214626640");
}

/** Why an entry names nothing this site can open, or null when it does. */
function entryNotice(read: WdkStrategyEntry): string | null {
  if (read.kind !== "otherSite") return null;
  if (read.siteId === null) return `Strategist has no site at ${read.host}.`;
  const other = siteShortName(read.siteId);
  return `That link names a ${other} strategy. Open it on the ${other} website.`;
}

export function OpenWdkStrategyDialog({
  open,
  onOpenChange,
  siteId,
}: OpenWdkStrategyDialogProps) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<"list" | "link">("list");
  const [pickedId, setPickedId] = useState<number | null>(null);
  const [entry, setEntry] = useState("");
  const [filter, setFilter] = useState("");
  const [savedOnly, setSavedOnly] = useState(false);

  const { data: sites } = useSuspenseQuery(sitesOptions());
  const read = readWdkStrategyEntry(entry, siteId, sites);
  const parsedEntryId = read.kind === "thisSite" ? read.wdkStrategyId : null;
  const notice = entryNotice(read);
  const site = siteShortName(siteId);

  const listing = useQuery({
    ...listAccountStrategiesQueryOptions(siteId),
    enabled: open && siteId !== "",
    meta: { shownInline: true },
  });
  const allStrategies = listing.data ?? [];
  const savedCount = allStrategies.filter((item) => item.isSaved === true).length;
  const offered = allStrategies.filter((item) =>
    matchesStrategyFilter(item, filter, savedOnly),
  );

  const selectedId = tab === "list" ? pickedId : parsedEntryId;

  const importStrategy = useMutation({
    mutationFn: (id: number) => openStrategy({ siteId, wdkStrategyId: id }),
    onSuccess: async (result, id) => {
      await queryClient.invalidateQueries({
        queryKey: listStrategiesQueryOptions({ siteId }).queryKey,
      });
      setPickedId(null);
      setEntry("");
      setFilter("");
      onOpenChange(false);
      toast.success("Strategy opened", {
        description: `${site} strategy ${id}`,
      });
      router.push(chatUrl(result.conversationId));
    },
    onError: (error) =>
      toast.error("Could not open that strategy", {
        description: toUserMessage(error),
      }),
  });

  const handleOpenSelected = (id: number | null) => {
    if (id !== null && !importStrategy.isPending) importStrategy.mutate(id);
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        className="flex max-h-[85vh] flex-col gap-4 overflow-hidden sm:max-w-2xl"
        data-testid="open-wdk-strategy-dialog"
      >
        <DialogHeader>
          <DialogTitle>Open a VEuPathDB strategy</DialogTitle>
          <DialogDescription>
            Bring an existing {site} strategy into a conversation to explore or extend
            it.
          </DialogDescription>
        </DialogHeader>

        <Tabs
          value={tab}
          onValueChange={(value) => setTab(value === "link" ? "link" : "list")}
          className="flex min-h-0 min-w-0 flex-1 flex-col"
        >
          <TabsList className="grid w-full grid-cols-2">
            <TabsTrigger value="list">{`My ${site} strategies`}</TabsTrigger>
            <TabsTrigger value="link">Paste link or ID</TabsTrigger>
          </TabsList>

          <TabsContent
            value="list"
            className="mt-3 flex min-h-0 min-w-0 flex-1 flex-col gap-2.5"
          >
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative min-w-48 flex-1">
                <Search
                  className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-muted-foreground"
                  aria-hidden
                />
                <input
                  type="text"
                  value={filter}
                  onChange={(event) => setFilter(event.target.value)}
                  placeholder="Filter by name or first step..."
                  aria-label="Filter your strategies"
                  data-testid="open-wdk-strategy-filter"
                  className="h-8 w-full rounded-md border border-input bg-transparent pr-3 pl-8 text-sm outline-none focus:ring-2 focus:ring-ring"
                />
              </div>
              <div
                role="group"
                aria-label="Strategy saved filter"
                className="inline-flex rounded-md border border-border bg-muted/30 p-0.5 text-xs"
              >
                <button
                  type="button"
                  onClick={() => setSavedOnly(false)}
                  aria-pressed={!savedOnly}
                  className={cn(
                    "rounded px-2.5 py-1 font-medium transition-colors",
                    !savedOnly
                      ? "bg-background text-foreground shadow-xs"
                      : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  {`All (${allStrategies.length})`}
                </button>
                <button
                  type="button"
                  onClick={() => setSavedOnly(true)}
                  aria-pressed={savedOnly}
                  className={cn(
                    "rounded px-2.5 py-1 font-medium transition-colors",
                    savedOnly
                      ? "bg-background text-foreground shadow-xs"
                      : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  {`Saved (${savedCount})`}
                </button>
              </div>
            </div>
            <div className="min-h-0 max-h-80 min-w-0 overflow-x-hidden overflow-y-auto rounded-md border border-border bg-card">
              <StrategyPickerList
                site={site}
                isPending={listing.isPending}
                error={listing.error}
                offered={offered}
                totalCount={allStrategies.length}
                pickedId={pickedId}
                onPick={setPickedId}
                onOpenNow={handleOpenSelected}
              />
            </div>
          </TabsContent>

          <TabsContent value="link" className="mt-3 min-w-0 space-y-2.5">
            <label
              htmlFor="open-wdk-strategy-entry"
              className="block text-sm font-medium text-foreground"
            >
              {`${site} strategy URL or numeric ID`}
            </label>
            <Input
              id="open-wdk-strategy-entry"
              value={entry}
              onChange={(event) => setEntry(event.target.value)}
              placeholder={exampleLink(sites, siteId)}
              aria-label="Strategy link or id"
              aria-describedby={notice === null ? undefined : NOTICE_ID}
              data-testid="open-wdk-strategy-input"
            />
            {notice !== null && (
              <p
                id={NOTICE_ID}
                className="text-sm text-destructive"
                role="status"
                data-testid="open-wdk-strategy-notice"
              >
                {notice}
              </p>
            )}
          </TabsContent>
        </Tabs>

        <DialogFooter>
          <Button
            type="button"
            variant="ghost"
            onClick={() => onOpenChange(false)}
            disabled={importStrategy.isPending}
          >
            Cancel
          </Button>
          <Button
            type="button"
            onClick={() => handleOpenSelected(selectedId)}
            disabled={selectedId === null}
            loading={importStrategy.isPending}
            data-testid="open-wdk-strategy-confirm"
          >
            {importStrategy.isPending ? "Opening..." : "Open in Strategist"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
