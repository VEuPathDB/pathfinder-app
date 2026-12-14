import { Lightbulb } from "lucide-react";
import type { ReactElement } from "react";

import { Shimmer } from "@/components/ai-elements/shimmer";

export function ModelLine({
  moving,
  text,
}: {
  moving: boolean;
  text: string;
}): ReactElement {
  return (
    <span className="flex min-w-0 items-center gap-2">
      <span data-testid="thinking-icon" aria-hidden className="shrink-0 text-primary">
        <Lightbulb className="size-3.5" />
      </span>
      {moving ? (
        <Shimmer
          as="span"
          className="text-sm font-medium text-foreground"
          duration={1.2}
        >
          {text}
        </Shimmer>
      ) : (
        <span className="text-sm font-medium text-foreground">{text}</span>
      )}
    </span>
  );
}
