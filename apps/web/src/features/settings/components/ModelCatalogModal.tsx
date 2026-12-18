"use client";

import { useState, type ReactNode } from "react";
import { ArrowDown, ArrowUp, Check } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import type { ModelCatalogEntry, ModelProvider } from "@strategist/shared";
import { listModelsQueryOptions } from "@strategist/shared/generated/hooks/useListModels";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Modal } from "@/lib/components/Modal";
import { ProviderIcon } from "@/lib/components/ProviderIcon";
import { formatCompactClean } from "@/features/settings/format";
import { useProviderPayers } from "@/lib/hooks/useProviderPayers";
import { readsLabel } from "@/lib/models/attachments";
import { formatCreditRate } from "@/lib/models/credits";
import { onOwnKey, selectable, type Payers } from "@/lib/models/payers";
import { PROVIDER_TABS } from "@/lib/models/providerMeta";

type SortKey =
  "name" | "contextSize" | "inputPrice" | "outputPrice" | "cachedInputPrice";
type SortDir = "asc" | "desc";

interface ModelCatalogModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSelect?: (modelId: string) => void;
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
      <ArrowUp className="ml-1 inline size-3" aria-hidden />
    ) : (
      <ArrowDown className="ml-1 inline size-3" aria-hidden />
    );
  }

  return (
    <Modal
      open={open}
      onClose={() => onOpenChange(false)}
      title="Model Catalog"
      maxWidth="max-w-4xl"
      showCloseButton
    >
      <div className="flex flex-col max-h-[80vh]">
        <div className="px-5 pt-5 pb-3">
          <h2 className="text-base font-semibold text-foreground">Model Catalog</h2>
          <p className="text-xs text-muted-foreground mt-0.5">
            Compare models by pricing, context size, and capabilities.
          </p>
        </div>

        <div className="px-5 pb-3 flex gap-1.5">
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

        <div className="flex-1 overflow-auto px-5 pb-2">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-border/50 text-left text-muted-foreground">
                <th className="pb-2 pr-3 font-medium">
                  <button
                    type="button"
                    onClick={() => toggleSort("name")}
                    className="hover:text-foreground transition-colors"
                  >
                    Model{sortIndicator("name")}
                  </button>
                </th>
                <th className="pb-2 px-3 font-medium text-right">
                  <button
                    type="button"
                    onClick={() => toggleSort("contextSize")}
                    className="hover:text-foreground transition-colors"
                  >
                    Context{sortIndicator("contextSize")}
                  </button>
                </th>
                <th className="pb-2 px-3 font-medium text-right">
                  <button
                    type="button"
                    onClick={() => toggleSort("inputPrice")}
                    className="hover:text-foreground transition-colors"
                  >
                    Input credits/MTok{sortIndicator("inputPrice")}
                  </button>
                </th>
                <th className="pb-2 px-3 font-medium text-right">
                  <button
                    type="button"
                    onClick={() => toggleSort("outputPrice")}
                    className="hover:text-foreground transition-colors"
                  >
                    Output credits/MTok{sortIndicator("outputPrice")}
                  </button>
                </th>
                <th className="pb-2 px-3 font-medium text-right">
                  <button
                    type="button"
                    onClick={() => toggleSort("cachedInputPrice")}
                    className="hover:text-foreground transition-colors"
                  >
                    Cached credits/MTok{sortIndicator("cachedInputPrice")}
                  </button>
                </th>
                <th className="pb-2 px-3 font-medium">Best For</th>
                {onSelect && <th className="pb-2 pl-3 font-medium w-16" />}
              </tr>
            </thead>
            <tbody>
              {filtered.map((model) => (
                <ModelRow
                  key={model.id}
                  model={model}
                  payers={payers}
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

        <div className="px-5 py-3 border-t border-border/40 text-[0.625rem] text-muted-foreground">
          Rates per 1M tokens in credits (1,000 credits = $20; own API keys use no
          credits)
        </div>
      </div>
    </Modal>
  );
}

function ModelRow({
  model,
  payers,
  onSelect,
  onClose,
}: {
  model: ModelCatalogEntry;
  payers: Payers | undefined;
  onSelect?: (modelId: string) => void;
  onClose: () => void;
}) {
  const isEnabled = selectable(model, payers);
  const ownKey = onOwnKey(model, payers);
  const supportsReasoning = model.supportsReasoning ?? false;
  const reads = readsLabel(model);
  const description =
    model.description != null && model.description !== "" ? model.description : "-";

  function handleSelect() {
    if (onSelect == null || !isEnabled) return;
    onSelect(model.id);
    onClose();
  }

  return (
    <tr
      className={`border-b border-border/20 ${
        isEnabled ? "hover:bg-muted/30 transition-colors" : "opacity-50"
      }`}
    >
      <td className="py-2.5 pr-3">
        <div className="flex items-center gap-2">
          <ProviderIcon provider={model.provider} size={14} />
          <div>
            <div className="font-medium text-foreground">{model.name}</div>
            <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[0.625rem] text-muted-foreground">
              {supportsReasoning && <span>reasoning</span>}
              {reads !== null && <span>{reads}</span>}
              {ownKey && <Badge variant="success">your key</Badge>}
              {!ownKey && model.deploymentMayPay !== true && (
                <Badge variant="secondary">needs your key</Badge>
              )}
            </div>
          </div>
        </div>
      </td>
      <td className="py-2.5 px-3 text-right text-muted-foreground tabular-nums">
        {formatCompactClean(model.contextSize ?? 0)}
      </td>
      <td className="py-2.5 px-3 text-right text-foreground tabular-nums">
        {ownKey ? "-" : formatCreditRate(model.inputPrice ?? 0)}
      </td>
      <td className="py-2.5 px-3 text-right text-foreground tabular-nums">
        {ownKey ? "-" : formatCreditRate(model.outputPrice ?? 0)}
      </td>
      <td className="py-2.5 px-3 text-right text-muted-foreground tabular-nums">
        {ownKey ? "-" : formatCreditRate(model.cachedInputPrice ?? 0)}
      </td>
      <td className="py-2.5 px-3 text-muted-foreground max-w-[160px] truncate">
        {description}
      </td>
      {onSelect && (
        <td className="py-2.5 pl-3">
          <Button
            type="button"
            size="xs"
            variant="secondary"
            disabled={!isEnabled}
            onClick={handleSelect}
          >
            <Check aria-hidden />
            Select
          </Button>
        </td>
      )}
    </tr>
  );
}
