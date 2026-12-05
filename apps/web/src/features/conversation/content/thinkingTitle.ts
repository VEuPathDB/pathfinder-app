const BOLD_LINE = /^\*\*([^*]+)\*\*$/;

export function thinkingTitle(summary: string): string | null {
  for (const line of summary.split("\n")) {
    const title = BOLD_LINE.exec(line.trim())?.[1]?.trim();
    if (title !== undefined && title !== "") return title;
  }
  return null;
}
