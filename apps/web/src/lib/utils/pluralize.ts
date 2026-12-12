/** Return the English plural form of a noun using regular orthography. */
export function pluralize(noun: string): string {
  if (noun.length === 0) return "";
  const lower = noun.toLowerCase();
  const prev = lower.charAt(lower.length - 2);
  if (lower.length >= 2 && lower.endsWith("y") && !"aeiou".includes(prev)) {
    return `${noun.slice(0, -1)}ies`;
  }
  if (
    lower.endsWith("s") ||
    lower.endsWith("x") ||
    lower.endsWith("z") ||
    lower.endsWith("ch") ||
    lower.endsWith("sh")
  ) {
    return `${noun}es`;
  }
  return `${noun}s`;
}

/** Format a count with its singular or plural noun and thousands separators. */
export function formatCount(count: number, noun: string, plural?: string): string {
  return `${count.toLocaleString()} ${count === 1 ? noun : (plural ?? pluralize(noun))}`;
}
