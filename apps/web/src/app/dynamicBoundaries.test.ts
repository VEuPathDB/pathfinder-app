import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

const SRC_ROOT = path.resolve(__dirname, "..");
const TEST_FILE_PATTERN = /\.(?:test|spec)\.(?:ts|tsx)$/;
const DYNAMIC_IMPORT_PATTERN =
  /\bimport\s+([A-Za-z_$][\w$]*)\s+from\s+["']next\/dynamic["']/;

interface DynamicCall {
  file: string;
  line: number;
  hasLocalSuspense: boolean;
}

function collectSourceFiles(dir: string): string[] {
  const files: string[] = [];
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const fullPath = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      files.push(...collectSourceFiles(fullPath));
    } else if (
      /\.(?:ts|tsx)$/.test(entry.name) &&
      !TEST_FILE_PATTERN.test(entry.name)
    ) {
      files.push(fullPath);
    }
  }
  return files;
}

function skipStringOrComment(source: string, index: number): number {
  const ch = source[index];
  const next = source[index + 1];
  if (ch === "/" && next === "/") {
    const end = source.indexOf("\n", index + 2);
    return end === -1 ? source.length : end + 1;
  }
  if (ch === "/" && next === "*") {
    const end = source.indexOf("*/", index + 2);
    return end === -1 ? source.length : end + 2;
  }
  if (ch === "'" || ch === '"' || ch === "`") {
    let i = index + 1;
    while (i < source.length) {
      if (source[i] === "\\") {
        i += 2;
        continue;
      }
      if (source[i] === ch) return i + 1;
      i += 1;
    }
    return source.length;
  }
  return index;
}

function splitTopLevelArgs(argsText: string): string[] {
  const parts: string[] = [];
  let start = 0;
  let depth = 0;
  let i = 0;
  while (i < argsText.length) {
    const skipped = skipStringOrComment(argsText, i);
    if (skipped > i) {
      i = skipped;
      continue;
    }
    const ch = argsText[i];
    if (ch === "(" || ch === "{" || ch === "[") depth += 1;
    else if (ch === ")" || ch === "}" || ch === "]") depth -= 1;
    else if (ch === "," && depth === 0) {
      parts.push(argsText.slice(start, i).trim());
      start = i + 1;
    }
    i += 1;
  }
  const tail = argsText.slice(start).trim();
  if (tail !== "") parts.push(tail);
  return parts;
}

function findDynamicCalls(filePath: string, source: string): DynamicCall[] {
  const importMatch = DYNAMIC_IMPORT_PATTERN.exec(source);
  if (importMatch === null) return [];
  const ident = importMatch[1];
  if (ident === undefined) return [];
  const calls: DynamicCall[] = [];
  let i = 0;
  let line = 1;
  while (i < source.length) {
    const skipped = skipStringOrComment(source, i);
    if (skipped > i) {
      for (let k = i; k < skipped; k += 1) {
        if (source[k] === "\n") line += 1;
      }
      i = skipped;
      continue;
    }
    if (source[i] === "\n") line += 1;
    const prev = i > 0 ? (source[i - 1] ?? "") : "";
    const startsIdent = !/[A-Za-z0-9_$.]/.test(prev) && source.startsWith(ident, i);
    if (startsIdent) {
      let cursor = i + ident.length;
      while (cursor < source.length && /\s/.test(source[cursor] ?? "")) {
        cursor += 1;
      }
      if (source[cursor] === "(") {
        const callLine = line;
        const argsStart = cursor + 1;
        let depth = 1;
        let j = argsStart;
        while (j < source.length && depth > 0) {
          const innerSkip = skipStringOrComment(source, j);
          if (innerSkip > j) {
            j = innerSkip;
            continue;
          }
          if (source[j] === "(") depth += 1;
          else if (source[j] === ")") depth -= 1;
          j += 1;
        }
        const args = splitTopLevelArgs(source.slice(argsStart, j - 1));
        const optionsArg = args[1] ?? "";
        const hasLocalSuspense =
          /\bloading\s*:/.test(optionsArg) || /\bssr\s*:\s*false\b/.test(optionsArg);
        calls.push({
          file: path.relative(SRC_ROOT, filePath),
          line: callLine,
          hasLocalSuspense,
        });
      }
    }
    i += 1;
  }
  return calls;
}

describe("next/dynamic Suspense boundaries", () => {
  it("wraps every next/dynamic call with loading or ssr: false", () => {
    const allCalls = collectSourceFiles(SRC_ROOT).flatMap((filePath) =>
      findDynamicCalls(filePath, readFileSync(filePath, "utf8")),
    );
    const files = allCalls.map((call) => call.file);
    const missing = allCalls
      .filter((call) => !call.hasLocalSuspense)
      .map((call) => `${call.file}:${String(call.line)}`);

    expect(files).toContain("features/conversation/content/ThinkingLine.tsx");
    expect(missing).toEqual([]);
  });
});
