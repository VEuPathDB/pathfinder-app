"use client";

import { modelMarkdownComponents } from "@/lib/markdown/modelImage";
import { normalizeLatex } from "@/lib/markdown/normalizeLatex";
import { cn } from "@/lib/utils/cn";
import { cjk } from "@streamdown/cjk";
import { code } from "@streamdown/code";
import { createMathPlugin } from "@streamdown/math";
import { mermaid } from "@streamdown/mermaid";
import type { ComponentProps } from "react";
import { memo } from "react";
import { Streamdown } from "streamdown";

const math = createMathPlugin({ singleDollarTextMath: true });
const streamdownPlugins = { cjk, code, math, mermaid };

export type MessageResponseProps = ComponentProps<typeof Streamdown>;

export const MessageResponse = memo(
  ({ className, children, ...props }: MessageResponseProps) => {
    const normalized =
      typeof children === "string" ? normalizeLatex(children) : (children ?? "");
    return (
      <Streamdown
        className={cn(
          "size-full [&>*:first-child]:mt-0 [&>*:last-child]:mb-0",
          className,
        )}
        plugins={streamdownPlugins}
        parseIncompleteMarkdown
        {...props}
        components={modelMarkdownComponents}
      >
        {normalized}
      </Streamdown>
    );
  },
  (prevProps, nextProps) =>
    prevProps.children === nextProps.children &&
    prevProps.isAnimating === nextProps.isAnimating,
);

MessageResponse.displayName = "MessageResponse";
