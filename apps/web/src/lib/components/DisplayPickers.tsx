"use client";

import { Minus, Plus, RotateCcw } from "lucide-react";

import { Button } from "@/components/ui/button";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import {
  clampTextScale,
  CONTENT_WIDTHS,
  CONTENT_WIDTH_LABELS,
  type ContentWidth,
  DEFAULT_TEXT_SCALE,
  MAX_TEXT_SCALE,
  MIN_TEXT_SCALE,
  TEXT_SCALE_PRESETS,
  TEXT_SCALE_STEP,
} from "@/lib/displaySettings";

export function DisplaySizePicker({
  textScale,
  onChange,
  compact = false,
}: {
  textScale: number;
  onChange: (scale: number) => void;
  compact?: boolean;
}) {
  const isPreset = TEXT_SCALE_PRESETS.some((preset) => preset === textScale);

  return (
    <div className={compact ? "space-y-2.5" : "space-y-3"}>
      <div className="flex flex-wrap items-center gap-1.5">
        <ToggleGroup
          type="single"
          variant="outline"
          size="sm"
          aria-label="Display size presets"
          className="flex-wrap"
          value={isPreset ? String(textScale) : ""}
          onValueChange={(next) => {
            const picked = TEXT_SCALE_PRESETS.find((preset) => String(preset) === next);
            if (picked !== undefined) onChange(picked);
          }}
        >
          {TEXT_SCALE_PRESETS.map((scale) => (
            <ToggleGroupItem
              key={scale}
              value={String(scale)}
              className={compact ? "px-1.5 text-xs" : "px-2 text-xs"}
            >
              {scale}%
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
        {textScale !== DEFAULT_TEXT_SCALE ? (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => onChange(DEFAULT_TEXT_SCALE)}
            aria-label="Reset display size"
            className="h-7 gap-1 px-2 text-xs text-muted-foreground hover:text-foreground"
          >
            <RotateCcw className="size-3" aria-hidden />
            Reset
          </Button>
        ) : null}
      </div>

      <div className="flex items-center gap-2">
        <Button
          type="button"
          variant="outline"
          size="icon-xs"
          aria-label="Decrease display size"
          disabled={textScale <= MIN_TEXT_SCALE}
          onClick={() => onChange(clampTextScale(textScale - TEXT_SCALE_STEP))}
        >
          <Minus className="size-3" aria-hidden />
        </Button>
        <input
          type="range"
          min={MIN_TEXT_SCALE}
          max={MAX_TEXT_SCALE}
          step={TEXT_SCALE_STEP}
          value={textScale}
          aria-label="Custom display size"
          onChange={(event) => onChange(clampTextScale(Number(event.target.value)))}
          className="h-1.5 flex-1 cursor-pointer accent-primary"
        />
        <Button
          type="button"
          variant="outline"
          size="icon-xs"
          aria-label="Increase display size"
          disabled={textScale >= MAX_TEXT_SCALE}
          onClick={() => onChange(clampTextScale(textScale + TEXT_SCALE_STEP))}
        >
          <Plus className="size-3" aria-hidden />
        </Button>
        <span className="w-11 text-right text-xs font-medium text-foreground tabular-nums">
          {textScale}%
        </span>
      </div>
    </div>
  );
}

export function ContentWidthPicker({
  contentWidth,
  onChange,
}: {
  contentWidth: ContentWidth;
  onChange: (width: ContentWidth) => void;
}) {
  return (
    <ToggleGroup
      type="single"
      variant="outline"
      size="sm"
      aria-label="Content width"
      value={contentWidth}
      onValueChange={(next) => {
        const picked = CONTENT_WIDTHS.find((w) => w === next);
        if (picked !== undefined) onChange(picked);
      }}
    >
      {CONTENT_WIDTHS.map((width) => (
        <ToggleGroupItem key={width} value={width} className="px-2.5 text-xs">
          {CONTENT_WIDTH_LABELS[width]}
        </ToggleGroupItem>
      ))}
    </ToggleGroup>
  );
}
