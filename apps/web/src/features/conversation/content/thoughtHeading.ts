const BOLD_LINE = /^\*\*([^*]+)\*\*$/;
const SENTENCE = /^.*?[.?!](?=\s|$)/;
const TITLE_AT_MOST = 80;
const CUT = "...";
const NO_SENTENCE = "Reasoning";
const SYMBOLS_ONLY = /^[\s*`_\-#>=~]*$/;

export interface ThoughtHeading {
  title: string;
  body: string;
}

function sentenceOf(line: string): string {
  if (SYMBOLS_ONLY.test(line)) return "";
  const plain = line.replace(/[*`]/g, "").replace(/\s+/g, " ").trim();
  const sentence = SENTENCE.exec(plain)?.[0] ?? plain;
  if (sentence.length <= TITLE_AT_MOST) return sentence;
  return `${sentence.slice(0, TITLE_AT_MOST - CUT.length).trimEnd()}${CUT}`;
}

function firstSentence(text: string): string {
  const said = text.split("\n").map(sentenceOf);
  return said.find((sentence) => sentence !== "") ?? NO_SENTENCE;
}

function titleOf(line: string): string | null {
  const title = BOLD_LINE.exec(line.trim())?.[1]?.trim();
  return title === undefined || title === "" ? null : title;
}

export function thoughtHeading(texts: readonly string[]): ThoughtHeading {
  const [first = "", ...later] = texts;
  const [lead = "", ...rest] = first.trim().split("\n");
  const heading = titleOf(lead);
  const own = heading === null ? first : rest.join("\n");
  const body = [own, ...later]
    .map((text) => text.trim())
    .filter((text) => text !== "")
    .join("\n\n");
  return { title: heading ?? firstSentence(first), body };
}
