"use client";

import type { Step, StepMark } from "@strategist/shared";
import type { ReactElement } from "react";

import { VennIcon } from "@/features/strategy/graph/components/VennIcon";
import {
  changeShape,
  type ShapeNode,
} from "@/features/strategy/graph/utils/changeShape";
import { cn } from "@/lib/utils/cn";

const MARK_BOX: Record<StepMark, string> = {
  added: "border-success bg-success/10",
  changed: "border-warning bg-warning/10",
  rewired: "border-border bg-muted",
  kept: "border-border bg-muted",
};

function Box({ count, mark }: { count: number | null; mark: StepMark }) {
  return (
    <span
      data-mark={mark}
      className={cn(
        "inline-flex h-5 min-w-8 shrink-0 items-center justify-center rounded border px-1 font-mono text-[10.5px] text-foreground",
        MARK_BOX[mark],
      )}
    >
      {count === null ? "..." : count.toLocaleString()}
    </span>
  );
}

function Shape({ node }: { node: ShapeNode }): ReactElement {
  switch (node.kind) {
    case "folded":
      return (
        <span className="shrink-0 font-mono text-[10.5px] text-muted-foreground">
          {`+${node.steps}`}
        </span>
      );
    case "step":
      return <Box count={node.count} mark={node.mark} />;
    case "transform":
      return (
        <>
          <Shape node={node.input} />
          <span aria-hidden className="text-muted-foreground">
            {">"}
          </span>
          <Box count={node.count} mark={node.mark} />
        </>
      );
    case "combine":
      return (
        <>
          {node.nested && <span className="text-muted-foreground">(</span>}
          <Shape node={node.primary} />
          <VennIcon operator={node.operator} width={18} />
          <Shape node={node.secondary} />
          {node.nested && <span className="text-muted-foreground">)</span>}
        </>
      );
  }
}

export function ChangeShape({
  steps,
  rootStepId,
  marks,
}: {
  steps: readonly Step[];
  rootStepId: string | null;
  marks: ReadonlyMap<string, StepMark>;
}): ReactElement | null {
  const shape = changeShape(steps, rootStepId, marks);
  if (shape === null) return null;
  return (
    <span
      data-testid="change-shape"
      aria-hidden
      className="inline-flex max-w-[45%] shrink-0 items-center gap-1 overflow-hidden whitespace-nowrap"
    >
      <Shape node={shape} />
    </span>
  );
}
