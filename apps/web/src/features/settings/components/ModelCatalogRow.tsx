"use client";

import { Check } from "lucide-react";
import type { ModelCatalogEntry } from "@strategist/shared";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ProviderIcon } from "@/lib/components/ProviderIcon";
import { formatCompactClean } from "@/features/settings/format";
import { readsLabel } from "@/lib/models/attachments";
import { usdToCredits } from "@/lib/models/credits";
import { onOwnKey, selectable, type Payers } from "@/lib/models/payers";

function formatRateCell(usdPerMillion: number): string {
  const credits = usdToCredits(usdPerMillion);
  return credits === 0 ? "0" : credits.toLocaleString();
}

export function ModelCatalogRow({
  model,
  payers,
  isSelected,
  onSelect,
  onClose,
}: {
  model: ModelCatalogEntry;
  payers: Payers | undefined;
  isSelected: boolean;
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
      className={
        isSelected
          ? "bg-primary/5"
          : isEnabled
            ? "transition-colors hover:bg-muted/30"
            : "opacity-60"
      }
    >
      <td className="py-3 pr-4">
        <div className="flex items-center gap-3">
          <span className="flex size-8 shrink-0 items-center justify-center rounded-md bg-muted/70 text-foreground">
            <ProviderIcon provider={model.provider} size={22} />
          </span>
          <div className="min-w-0">
            <div className="font-semibold text-foreground">{model.name}</div>
            <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[0.6875rem] text-muted-foreground">
              {supportsReasoning && <span>reasoning</span>}
              {reads !== null && <span>{reads}</span>}
              {ownKey && <Badge variant="success">your key</Badge>}
              {!ownKey && model.deploymentMayPay !== true && (
                <Badge variant="secondary">Bring your own key</Badge>
              )}
            </div>
          </div>
        </div>
      </td>
      <td className="px-3 py-3 text-right whitespace-nowrap text-muted-foreground tabular-nums">
        {formatCompactClean(model.contextSize ?? 0)}
      </td>
      <td className="px-3 py-3 text-right font-medium whitespace-nowrap text-foreground tabular-nums">
        {ownKey ? "-" : formatRateCell(model.inputPrice ?? 0)}
      </td>
      <td className="px-3 py-3 text-right font-medium whitespace-nowrap text-foreground tabular-nums">
        {ownKey ? "-" : formatRateCell(model.outputPrice ?? 0)}
      </td>
      <td className="px-3 py-3 text-right whitespace-nowrap text-muted-foreground tabular-nums">
        {ownKey ? "-" : formatRateCell(model.cachedInputPrice ?? 0)}
      </td>
      <td className="max-w-[18rem] min-w-[14rem] px-4 py-3 leading-snug whitespace-normal text-muted-foreground">
        {description}
      </td>
      {onSelect && (
        <td className="py-3 pl-2 text-right whitespace-nowrap">
          {isSelected ? (
            <Button type="button" size="xs" variant="default" disabled>
              <Check className="size-3.5" aria-hidden />
              Selected
            </Button>
          ) : isEnabled ? (
            <Button type="button" size="xs" variant="secondary" onClick={handleSelect}>
              Select
            </Button>
          ) : (
            <Button type="button" size="xs" variant="secondary" disabled>
              Own key only
            </Button>
          )}
        </td>
      )}
    </tr>
  );
}
