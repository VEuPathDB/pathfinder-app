"use client";

import { ALargeSmall, SlidersHorizontal } from "lucide-react";
import { useShallow } from "zustand/react/shallow";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { ContentWidthPicker, DisplaySizePicker } from "@/lib/components/DisplayPickers";
import { useSettingsModalStore } from "@/state/useSettingsModalStore";
import { useSettingsStore } from "@/state/useSettingsStore";

export interface DisplaySizeControlProps {
  side?: "top" | "right" | "bottom" | "left";
  align?: "start" | "center" | "end";
}

export function DisplaySizeControl({
  side = "top",
  align = "start",
}: DisplaySizeControlProps) {
  const { textScale, setTextScale, contentWidth, setContentWidth } = useSettingsStore(
    useShallow((s) => ({
      textScale: s.textScale,
      setTextScale: s.setTextScale,
      contentWidth: s.contentWidth,
      setContentWidth: s.setContentWidth,
    })),
  );

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          type="button"
          variant="ghost"
          size="icon-sm"
          aria-label="Display size"
          title="Display size"
          className="text-muted-foreground hover:text-foreground"
        >
          <ALargeSmall className="h-4 w-4" aria-hidden="true" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent
        side={side}
        align={align}
        sideOffset={8}
        className="w-auto space-y-3 p-3"
      >
        <div>
          <div className="mb-1.5 flex items-center justify-between gap-4 px-0.5 text-xs">
            <span className="font-medium text-foreground">Display size</span>
            <span className="tabular-nums text-muted-foreground">{textScale}%</span>
          </div>
          <DisplaySizePicker textScale={textScale} onChange={setTextScale} compact />
        </div>

        <div className="border-t border-border pt-2.5">
          <div className="mb-1.5 px-0.5 text-xs font-medium text-foreground">
            Content width
          </div>
          <ContentWidthPicker contentWidth={contentWidth} onChange={setContentWidth} />
        </div>

        <div className="border-t border-border pt-2">
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => useSettingsModalStore.getState().open("display")}
            className="h-7 w-full justify-start gap-2 px-1.5 text-xs text-muted-foreground hover:text-foreground"
          >
            <SlidersHorizontal className="size-3.5" aria-hidden />
            Display settings...
          </Button>
        </div>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
