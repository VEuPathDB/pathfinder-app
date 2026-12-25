"use client";

import { useState } from "react";
import dynamic from "next/dynamic";
import { ChevronDown } from "lucide-react";
import type { ModelCatalogEntry } from "@strategist/shared";
import { ProviderIcon } from "@/lib/components/ProviderIcon";

const ModelCatalogModal = dynamic(
  () =>
    import("@/features/settings/components/ModelCatalogModal").then(
      (module) => module.ModelCatalogModal,
    ),
  { loading: () => null },
);

interface ModelPickerProps {
  models: ModelCatalogEntry[];
  selectedModelId: string | null;
  onSelect: (modelId: string) => void;
  disabled?: boolean;
  serverDefaultId?: string | null;
}

export function ModelPicker({
  models,
  selectedModelId,
  onSelect,
  disabled,
  serverDefaultId,
}: ModelPickerProps) {
  const [catalogOpen, setCatalogOpen] = useState(false);

  const selectedModel = models.find((m) => m.id === selectedModelId);
  const serverDefaultModel =
    serverDefaultId != null && serverDefaultId !== ""
      ? models.find((m) => m.id === serverDefaultId)
      : null;
  const activeModel = selectedModel ?? serverDefaultModel ?? null;
  const displayName = activeModel?.name ?? "Default";

  return (
    <>
      <button
        type="button"
        disabled={(disabled ?? false) || models.length === 0}
        onClick={() => setCatalogOpen(true)}
        className="inline-flex items-center gap-1.5 rounded-md border border-border bg-card px-2.5 py-1 text-xs font-medium text-foreground transition hover:border-input hover:bg-accent disabled:cursor-not-allowed disabled:opacity-50"
        aria-label={`Select model: ${displayName}`}
      >
        {activeModel !== null && (
          <ProviderIcon
            provider={activeModel.provider}
            size={16}
            className="shrink-0 text-foreground"
          />
        )}
        <span className="max-w-[160px] truncate">{displayName}</span>
        <ChevronDown className="h-3.5 w-3.5 text-muted-foreground" aria-hidden />
      </button>

      {catalogOpen && (
        <ModelCatalogModal
          open={catalogOpen}
          onOpenChange={setCatalogOpen}
          onSelect={onSelect}
          selectedModelId={activeModel?.id ?? null}
        />
      )}
    </>
  );
}
