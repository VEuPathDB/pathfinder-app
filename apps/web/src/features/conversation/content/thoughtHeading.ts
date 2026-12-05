const BOLD_LINE = /^\*\*([^*]+)\*\*$/;

export interface ThoughtHeading {
  title: string | null;
  body: string;
}

function titleOf(line: string): string | null {
  const title = BOLD_LINE.exec(line.trim())?.[1]?.trim();
  return title === undefined || title === "" ? null : title;
}

export function thoughtHeading(texts: readonly string[]): ThoughtHeading {
  const [first = "", ...later] = texts;
  const [lead = "", ...rest] = first.trim().split("\n");
  const title = titleOf(lead);
  const own = title === null ? first : rest.join("\n");
  const body = [own, ...later]
    .map((text) => text.trim())
    .filter((text) => text !== "")
    .join("\n\n");
  return { title, body };
}
