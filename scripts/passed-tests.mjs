import { readFileSync } from "node:fs";
import { join, relative } from "node:path";

function specs(suite) {
  return [...(suite.specs ?? []), ...(suite.suites ?? []).flatMap(specs)];
}

export function passedLocations(report, cwd) {
  const root = relative(cwd, report.config.rootDir);
  const passed = report.suites
    .flatMap(specs)
    .filter((spec) => spec.tests.length > 0 && spec.tests.every((test) => test.status === "expected"))
    .map((spec) => `${join(root, spec.file)}:${spec.line}`);
  return [...new Set(passed)];
}

const invokedDirectly = process.argv[1]?.endsWith("passed-tests.mjs");
if (invokedDirectly) {
  const [reportPath, cwd] = process.argv.slice(2);
  const report = JSON.parse(readFileSync(reportPath, "utf8"));
  for (const location of passedLocations(report, cwd)) {
    console.log(location);
  }
}
