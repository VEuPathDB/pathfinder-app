"use client";

import { useState, type ReactNode } from "react";
import { ArrowDown, ArrowUp } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import type { ModelCatalogEntry, ModelProvider } from "@strategist/shared";
import { listModelsQueryOptions } from "@strategist/shared/generated/hooks/useListModels";
import { Button } from "@/components/ui/button";
import { Modal } from "@/lib/components/Modal";
import { useProviderPayers } from "@/lib/hooks/useProviderPayers";
import { PROVIDER_TABS } from "@/lib/models/providerMeta";

import { ModelCatalogRow } from "./ModelCatalogRow";

type SortKey =
  "name" | "contextSize" | "inputPrice" | "outputPrice" | "cachedInputPrice";
type SortDir = "asc" | "desc";

interface ModelCatalogModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSelect?: (modelId: string) => void;
  selectedModelId?: string | null;
}

function compareModels(
  a: ModelCatalogEntry,
  b: ModelCatalogEntry,
  key: SortKey,
  dir: SortDir,
): number {
  const valA = a[key];
  const valB = b[key];
  if (typeof valA === "string" && typeof valB === "string") {
    return dir === "asc" ? valA.localeCompare(valB) : valB.localeCompare(valA);
  }
  const numA = typeof valA === "number" ? valA : 0;
  const numB = typeof valB === "number" ? valB : 0;
  return dir === "asc" ? numA - numB : numB - numA;
}

export function ModelCatalogModal({
  open,
  onOpenChange,
  onSelect,
  selectedModelId = null,
}: ModelCatalogModalProps) {
  const { data } = useQuery(listModelsQueryOptions());
  const { payers } = useProviderPayers();
  const catalog = data?.models ?? [];
  const [providerFilter, setProviderFilter] = useState<"all" | ModelProvider>("all");
  const [sortKey, setSortKey] = useState<SortKey>("inputPrice");
  const [sortDir, setSortDir] = useState<SortDir>("asc");

  const presentProviders = new Set(catalog.map((m) => m.provider));
  const availableProviders = PROVIDER_TABS.filter(
    (t) => t.key === "all" || presentProviders.has(t.key),
  );

  const filteredBase =
    providerFilter === "all"
      ? catalog
      : catalog.filter((m) => m.provider === providerFilter);
  const filtered = [...filteredBase].sort((a, b) =>
    compareModels(a, b, sortKey, sortDir),
  );

  function toggleSort(key: SortKey) {
    if (sortKey === key) {
      setSortDir(sortDir === "asc" ? "desc" : "asc");
    } else {
      setSortKey(key);
      setSortDir("asc");
    }
  }

  function sortIndicator(key: SortKey): ReactNode {
    if (sortKey !== key) return null;
    return sortDir === "asc" ? (
      <ArrowUp className="size-3 shrink-0" aria-hidden />
    ) : (
      <ArrowDown className="size-3 shrink-0" aria-hidden />
    );
  }

  return (
    <Modal
      open={open}
      onClose={() => onOpenChange(false)}
      title="Model Catalog"
      maxWidth="max-w-5xl"
      showCloseButton
    >
      <div className="flex max-h-[82vh] flex-col overflow-hidden">
        <div className="shrink-0 px-6 pt-5 pb-3">
          <h2 className="text-base font-semibold text-foreground">Model Catalog</h2>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Compare models by context size, credits per 1M tokens, and capabilities.
          </p>
        </div>

        <div className="flex shrink-0 gap-1.5 px-6 pb-3">
          {availableProviders.map((tab) => (
            <Button
              key={tab.key}
              type="button"
              size="xs"
              variant={providerFilter === tab.key ? "default" : "secondary"}
              onClick={() => setProviderFilter(tab.key)}
            >
              {tab.label}
            </Button>
          ))}
        </div>

        <div className="min-h-0 flex-1 overflow-auto px-6 pb-3">
          <table className="w-full border-collapse text-xs">
            <thead className="sticky top-0 z-10 bg-card">
              <tr className="border-b border-border text-left text-muted-foreground">
                <th className="py-2 pr-4 font-medium whitespace-nowrap">
                  <button
                    type="button"
                    onClick={() => toggleSort("name")}
                    className="inline-flex items-center gap-1 whitespace-nowrap transition-colors hover:text-foreground"
                  >
                    <span>Model</span>
                    {sortIndicator("name")}
                  </button>
                </th>
                <th className="px-3 py-2 text-right font-medium whitespace-nowrap">
                  <button
                    type="button"
                    onClick={() => toggleSort("contextSize")}
                    className="inline-flex items-center justify-end gap-1 whitespace-nowrap transition-colors hover:text-foreground"
                  >
                    <span>Context</span>
                    {sortIndicator("contextSize")}
                  </button>
                </th>
                <th className="px-3 py-2 text-right font-medium whitespace-nowrap">
                  <button
                    type="button"
                    onClick={() => toggleSort("inputPrice")}
                    className="inline-flex items-center justify-end gap-1 whitespace-nowrap transition-colors hover:text-foreground"
                  >
                    <span>Input</span>
                    {sortIndicator("inputPrice")}
                  </button>
                </th>
                <th className="px-3 py-2 text-right font-medium whitespace-nowrap">
                  <button
                    type="button"
                    onClick={() => toggleSort("outputPrice")}
                    className="inline-flex items-center justify-end gap-1 whitespace-nowrap transition-colors hover:text-foreground"
                  >
                    <span>Output</span>
                    {sortIndicator("outputPrice")}
                  </button>
                </th>
                <th className="px-3 py-2 text-right font-medium whitespace-nowrap">
                  <button
                    type="button"
                    onClick={() => toggleSort("cachedInputPrice")}
                    className="inline-flex items-center justify-end gap-1 whitespace-nowrap transition-colors hover:text-foreground"
                  >
                    <span>Cached</span>
                    {sortIndicator("cachedInputPrice")}
                  </button>
                </th>
                <th className="px-4 py-2 font-medium whitespace-nowrap">Best For</th>
                {onSelect && (
                  <th className="w-24 py-2 pl-2 font-medium whitespace-nowrap" />
                )}
              </tr>
            </thead>
            <tbody className="divide-y divide-border/30">
              {filtered.map((model) => (
                <ModelCatalogRow
                  key={model.id}
                  model={model}
                  payers={payers}
                  isSelected={selectedModelId === model.id}
                  {...(onSelect != null ? { onSelect } : {})}
                  onClose={() => onOpenChange(false)}
                />
              ))}
              {filtered.length === 0 && (
                <tr>
                  <td
                    colSpan={onSelect ? 7 : 6}
                    className="py-8 text-center text-muted-foreground"
                  >
                    No models found for this provider.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        <div className="shrink-0 border-t border-border/50 bg-muted/20 px-6 py-2.5 text-xs text-muted-foreground">
          Input, Output, and Cached rates are in credits per 1M tokens (1,000 credits =
          $20; bringing your own API key uses no credits).
        </div>
      </div>
    </Modal>
  );
}
