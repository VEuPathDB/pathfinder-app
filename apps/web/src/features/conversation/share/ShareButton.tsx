"use client";

import { Share2 } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils/cn";
import { useConversationExists } from "@/state/useConversationExists";

import { ShareDialog } from "./ShareDialog";

export function ShareButton({
  conversationId,
  onPhone,
}: {
  conversationId: string;
  onPhone: boolean;
}) {
  const exists = useConversationExists(conversationId);
  const [open, setOpen] = useState(false);
  if (!exists) return null;
  return (
    <>
      <Button
        type="button"
        variant="ghost"
        size={onPhone ? "icon" : "icon-sm"}
        aria-label="Share"
        title="Share"
        onClick={() => setOpen(true)}
        className={cn(
          "text-muted-foreground transition-colors hover:text-foreground active:scale-[0.98]",
          onPhone && "size-11 shrink-0",
        )}
      >
        <Share2 className={onPhone ? "size-3.5" : "h-4 w-4"} aria-hidden />
      </Button>
      {open ? (
        <ShareDialog conversationId={conversationId} open onOpenChange={setOpen} />
      ) : null}
    </>
  );
}
