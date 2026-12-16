"use client";

import { ALargeSmall } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { TEXT_SCALES } from "@/lib/textScale";
import { useSettingsStore } from "@/state/useSettingsStore";

export function DisplaySizeControl() {
  const textScale = useSettingsStore((s) => s.textScale);
  const setTextScale = useSettingsStore((s) => s.setTextScale);

  return (
    <DropdownMenu>
      <Tooltip>
        <TooltipTrigger asChild>
          <DropdownMenuTrigger asChild>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label="Display size"
              className="h-9 w-9 rounded-lg text-muted-foreground hover:text-foreground"
            >
              <ALargeSmall className="h-4 w-4" aria-hidden="true" />
            </Button>
          </DropdownMenuTrigger>
        </TooltipTrigger>
        <TooltipContent side="right">Display size</TooltipContent>
      </Tooltip>
      <DropdownMenuContent
        side="right"
        align="end"
        sideOffset={8}
        className="w-auto p-2.5"
      >
        <div className="mb-2 flex items-center justify-between gap-4 px-0.5 text-xs">
          <span className="font-medium text-foreground">Display size</span>
          <span className="tabular-nums text-muted-foreground">{textScale}%</span>
        </div>
        <ToggleGroup
          type="single"
          variant="outline"
          size="sm"
          aria-label="Display size"
          value={String(textScale)}
          onValueChange={(next) => {
            const picked = TEXT_SCALES.find((scale) => String(scale) === next);
            if (picked !== undefined) setTextScale(picked);
          }}
        >
          {TEXT_SCALES.map((scale) => (
            <ToggleGroupItem
              key={scale}
              value={String(scale)}
              className="px-2.5 text-xs"
            >
              {scale}%
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
