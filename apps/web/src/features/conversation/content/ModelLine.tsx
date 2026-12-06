import type { ModelProvider } from "@strategist/shared";
import type { ReactElement } from "react";

import { Shimmer } from "@/components/ai-elements/shimmer";
import { ProviderIcon } from "@/lib/components/ProviderIcon";

export function ModelLine({
  provider,
  moving,
  text,
}: {
  provider: ModelProvider | null;
  moving: boolean;
  text: string;
}): ReactElement {
  return (
    <span className="flex min-w-0 items-center gap-2">
      {provider !== null && (
        <span data-testid="model-icon" data-provider={provider} className="shrink-0">
          <ProviderIcon
            provider={provider}
            size={14}
            className="text-muted-foreground"
          />
        </span>
      )}
      {moving ? (
        <Shimmer as="span" className="text-sm font-medium" duration={1.2}>
          {text}
        </Shimmer>
      ) : (
        <span className="text-sm text-muted-foreground">{text}</span>
      )}
    </span>
  );
}
