import { Lightbulb } from "lucide-react";
import type { ReactElement } from "react";

import { Shimmer } from "@/components/ai-elements/shimmer";

export function ThinkingIcon(): ReactElement {
  return (
    <span data-testid="thinking-icon" aria-hidden className="inline-flex">
      <Lightbulb className="size-4" />
    </span>
  );
}

export function ModelLine({
  moving,
  text,
}: {
  moving: boolean;
  text: string;
}): ReactElement {
  return moving ? (
    <Shimmer as="span" className="text-sm font-medium text-foreground" duration={1.2}>
      {text}
    </Shimmer>
  ) : (
    <span className="text-sm font-medium text-foreground">{text}</span>
  );
}
