import { z } from "zod";

const withdrawnMark = z.object({
  strategist: z.object({ withdrawn: z.literal(true) }),
});

interface TextLike {
  readonly type: string;
  readonly text?: string;
  readonly providerMetadata?: unknown;
}

/** Whether the runtime withdrew the streamed text part this metadata closed. */
export function isWithdrawnText(providerMetadata: unknown): boolean {
  return withdrawnMark.safeParse(providerMetadata).success;
}

/** The text parts a reader is shown, each withdrawn draft left out. */
export function shownTexts(parts: readonly TextLike[]): string[] {
  return parts.flatMap((part) =>
    part.type === "text" && !isWithdrawnText(part.providerMetadata)
      ? [part.text ?? ""]
      : [],
  );
}
