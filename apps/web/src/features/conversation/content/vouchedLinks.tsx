"use client";

import { replyLinksSchema } from "@strategist/shared/generated/zod/replyLinksSchema";
import { createContext, use, type ComponentProps, type ReactElement } from "react";

import type { StructuralPart } from "../parts";

export const VouchedLinks = createContext<ReadonlySet<string>>(new Set());

function isLinksPart(part: StructuralPart): boolean {
  return (
    part.type === "data-reply-links" ||
    (part.type === "data" && part.name === "reply-links")
  );
}

export function vouchedLinksKeyOf(content: readonly StructuralPart[]): string {
  const links: string[] = [];
  for (const part of content) {
    if (!isLinksPart(part)) continue;
    const parsed = replyLinksSchema.safeParse(part.data);
    if (parsed.success && parsed.data.links !== undefined) {
      links.push(...parsed.data.links);
    }
  }
  return links.join("\n");
}

const EMPTY_LINKS: ReadonlySet<string> = new Set();

export function vouchedLinksOf(
  contentOrKey: readonly StructuralPart[] | string,
): ReadonlySet<string> {
  if (typeof contentOrKey === "string") {
    return contentOrKey === "" ? EMPTY_LINKS : new Set(contentOrKey.split("\n"));
  }
  return new Set(
    contentOrKey
      .filter(isLinksPart)
      .flatMap((part) => replyLinksSchema.safeParse(part.data).data?.links ?? []),
  );
}

export function recordPageOf(
  id: string,
  vouched: ReadonlySet<string>,
): string | undefined {
  const tail = `/${encodeURIComponent(id)}`;
  return [...vouched].find(
    (href) => href.includes("/app/record/") && href.endsWith(tail),
  );
}

type VouchedLinkProps = ComponentProps<"a"> & { node?: unknown };

export function VouchedLink({ href, children }: VouchedLinkProps): ReactElement {
  const vouched = use(VouchedLinks);
  if (href === undefined || !vouched.has(href)) return <span>{children}</span>;
  return (
    <a href={href} target="_blank" rel="noopener noreferrer">
      {children}
    </a>
  );
}
