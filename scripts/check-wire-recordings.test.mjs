import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import {
  chmodSync,
  mkdtempSync,
  mkdirSync,
  readdirSync,
  readFileSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { gzipSync } from "node:zlib";

import {
  CAP_BYTES,
  NAMES_CHECKED_FROM,
  fenceOffences,
  placeholderNameOffences,
  recordingOffences,
  sizeOffences,
} from "./check-wire-recordings.mjs";

const JWT = ["eyJhbGciOiJFUzUxMiJ9", "eyJzdWIiOiIxIn0", "c2ln"].join(".");

function tree(files) {
  const root = mkdtempSync(join(tmpdir(), "wire-"));
  for (const [name, content] of Object.entries(files)) {
    mkdirSync(join(root, name, ".."), { recursive: true });
    writeFileSync(join(root, name), name.endsWith(".gz") ? gzipSync(content) : content);
  }
  return root;
}

const CLEAN = {
  "manifest.json": '{"cassettes": 1}\n',
  "stack.jsonl": '{"cassette": "stack"}\n',
  "cassettes/feature@plasmodb/a.spec.ts/one-1.jsonl": '{"path": "/users/900000001/steps"}\n',
  "bodies/ab/abcd.gz": '{"email": "e2e-account@strategist.test"}',
};

test("a clean tree passes", () => {
  assert.deepEqual(recordingOffences(tree(CLEAN), {}), []);
  assert.deepEqual(sizeOffences(tree(CLEAN)), []);
});

test("a token inside a gzipped body fails naming the file", () => {
  const root = tree({ ...CLEAN, "bodies/cd/cdef.gz": `{"t": "${JWT}"}` });
  assert.deepEqual(recordingOffences(root, {}), ["bodies/cd/cdef.gz: a token"]);
});

test("the word password fails", () => {
  const root = tree({ ...CLEAN, "stack.jsonl": '{"body": "passwd=1&Password=x"}\n' });
  assert.deepEqual(recordingOffences(root, {}), ["stack.jsonl: the word password"]);
});

test("the account password fails URL-encoded", () => {
  const root = tree({ ...CLEAN, "stack.jsonl": '{"body": "pw=a%2Bb%20c"}\n' });
  assert.deepEqual(recordingOffences(root, { password: "a+b c" }), [
    "stack.jsonl: the account password",
  ]);
});

test("the account password fails", () => {
  const root = tree({ ...CLEAN, "stack.jsonl": '{"body": "s3cret-Value"}\n' });
  assert.deepEqual(recordingOffences(root, { password: "s3cret-Value" }), [
    "stack.jsonl: the account password",
  ]);
});

test("a site link that names a password page passes", () => {
  const root = tree({
    ...CLEAN,
    "stack.jsonl": '{"changePasswordUrl": "https://auth.example.org/eupathdb-changePassword.html"}\n',
  });
  assert.deepEqual(recordingOffences(root, {}), []);
});

test("the account email and user id fail when the shell names them", () => {
  const root = tree({
    ...CLEAN,
    "stack.jsonl": '{"to": "Researcher%40Example.org", "path": "/users/376543210/steps"}\n',
  });
  const account = { email: "researcher@example.org", userId: "376543210" };
  assert.deepEqual(recordingOffences(root, account), [
    "stack.jsonl: the account email",
    "stack.jsonl: the account user id",
  ]);
});

function cassette(recordedAt, ...writes) {
  const header = { cassette: "c", recorded_at: recordedAt };
  const records = writes.map(([method, path, body], seq) => ({
    seq,
    method,
    path,
    body: JSON.stringify(body),
    body_base64: false,
  }));
  return [header, ...records].map((line) => JSON.stringify(line)).join("\n") + "\n";
}

const STRATEGIES = "/plasmo.qa/service/users/900000001/strategies";

test("a strategy write named after the thread placeholder fails", () => {
  const root = tree({
    ...CLEAN,
    "cassettes/turns@plasmodb/a.spec.ts/one-1.jsonl": cassette(
      "2026-12-02T10:00:00Z",
      ["POST", STRATEGIES, { name: "find kinases", stepTree: { stepId: 1 } }],
      ["PATCH", `${STRATEGIES}/214693390`, { name: "New Conversation (1)" }],
      ["PATCH", `${STRATEGIES}/214693390/step-tree`, { name: "New Conversation" }],
    ),
  });
  const offence = 'seq 1 names the strategy "New Conversation (1)"';
  assert.deepEqual(placeholderNameOffences(root), [
    `cassettes/turns@plasmodb/a.spec.ts/one-1.jsonl: ${offence}`,
  ]);
});

test("a recording made before the rule is not read for the placeholder", () => {
  const root = tree({
    ...CLEAN,
    "cassettes/turns@plasmodb/a.spec.ts/one-1.jsonl": cassette("2026-11-30T13:53:26Z", [
      "POST",
      STRATEGIES,
      { name: "New Conversation" },
    ]),
  });
  assert.deepEqual(placeholderNameOffences(root), []);
  assert.equal(NAMES_CHECKED_FROM < "2026-12-02T10:00:00Z", true);
});

test("a tree over the cap fails naming its size", () => {
  const root = tree(CLEAN);
  writeFileSync(join(root, "bodies/big.gz"), Buffer.alloc(CAP_BYTES + 1));
  const [offence] = sizeOffences(root);
  assert.match(offence, /^the recordings hold 40\.0 MB, over the 40 MB cap$/);
});

const SITES = `sites:
  plasmodb:
    base_url: https://qa.plasmodb.org/plasmo.qa/service
  toxodb:
    base_url: https://qa.toxodb.org/toxo.qa/service
`;

test("every QA host of e2e-sites.yaml is fenced", () => {
  const overlay = `x-fence: &fence
  - "qa.plasmodb.org:127.0.0.1"
  - "api.openai.com:127.0.0.1"
`;
  assert.deepEqual(fenceOffences(SITES, overlay), [
    "docker-compose.e2e.yml fences no qa.toxodb.org",
  ]);
  assert.deepEqual(fenceOffences(SITES, `${overlay}  - "qa.toxodb.org:127.0.0.1"\n`), []);
});

test("a wire command runs its command in the wdk-wire service", () => {
  const bin = mkdtempSync(join(tmpdir(), "fake-docker-"));
  writeFileSync(join(bin, "docker"), '#!/bin/sh\nprintf "%s\\n" "$@"\n');
  chmodSync(join(bin, "docker"), 0o755);
  const functions = readFileSync("scripts/e2e-wire.sh", "utf8").split('\ncase "${1:-}" in')[0];
  const script = `${functions}\nwire_command -v /a:/b -- python -m wire merge /b\n`;

  const words = execFileSync("bash", ["-c", script], {
    env: { ...process.env, PATH: `${bin}:${process.env.PATH}` },
    encoding: "utf8",
  }).split("\n").filter(Boolean);

  const service = words.indexOf("wdk-wire");
  assert.deepEqual(words.slice(service - 2, service), ["-v", "/a:/b"]);
  assert.deepEqual(words.slice(service + 1), ["python", "-m", "wire", "merge", "/b"]);
});

test("a replay starts on a new database", () => {
  const bin = mkdtempSync(join(tmpdir(), "fake-docker-"));
  writeFileSync(join(bin, "docker"), '#!/bin/sh\nprintf "%s\\n" "$@"\n');
  chmodSync(join(bin, "docker"), 0o755);
  const functions = readFileSync("scripts/e2e-wire.sh", "utf8").split('\ncase "${1:-}" in')[0];
  const script = `${functions}\nwait_for_stack() { :; }\nstart_replay ./wire\n`;

  const words = execFileSync("bash", ["-c", script], {
    env: { ...process.env, PATH: `${bin}:${process.env.PATH}` },
    encoding: "utf8",
  }).split("\n").filter(Boolean);

  const recreated = words.slice(words.indexOf("--force-recreate") + 1);
  assert.equal(recreated.includes("db"), true);
});

test("a record run removes its temporary directories when it ends", () => {
  const temp = mkdtempSync(join(tmpdir(), "record-temp-"));
  const logs = mkdtempSync(join(tmpdir(), "record-logs-"));
  const wire = mkdtempSync(join(tmpdir(), "record-wire-"));
  const functions = readFileSync("scripts/e2e-wire.sh", "utf8").split('\ncase "${1:-}" in')[0];
  const script = `${functions}
WIRE=${wire}
RECORD_LOGS=${logs}/record-stack.log
need_account() { :; }
read_tests() { :; }
compose() { :; }
wait_for_stack() { :; }
start_replay() { :; }
suite() { :; }
wire_command() { :; }
node() { [ "$1" = scripts/passed-tests.mjs ] && echo e2e/a.spec.ts:3; return 0; }
record --test a.spec.ts:3
`;

  execFileSync("bash", ["-c", script], {
    env: { ...process.env, TMPDIR: temp },
    encoding: "utf8",
    stdio: ["ignore", "pipe", "pipe"],
  });

  assert.deepEqual(readdirSync(temp), []);
});

test("a record run replays only the specs whose every test passed", async () => {
  const { passedLocations } = await import("./passed-tests.mjs");
  const spec = (file, line, ...statuses) => ({
    file,
    line,
    tests: statuses.map((status) => ({ status })),
  });
  const report = {
    config: { rootDir: "/repo/apps/web/e2e" },
    suites: [
      {
        specs: [spec("a.spec.ts", 3, "expected")],
        suites: [
          {
            specs: [
              spec("b.spec.ts", 7, "expected", "unexpected"),
              spec("b.spec.ts", 9, "skipped"),
              spec("b.spec.ts", 12, "expected", "expected"),
            ],
          },
        ],
      },
    ],
  };

  assert.deepEqual(passedLocations(report, "/repo/apps/web"), [
    "e2e/a.spec.ts:3",
    "e2e/b.spec.ts:12",
  ]);
});

test("a record run keeps the record stack's logs before the self-check replaces it", () => {
  const temp = mkdtempSync(join(tmpdir(), "record-temp-"));
  const wire = mkdtempSync(join(tmpdir(), "record-wire-"));
  const results = mkdtempSync(join(tmpdir(), "record-results-"));
  const functions = readFileSync("scripts/e2e-wire.sh", "utf8").split('\ncase "${1:-}" in')[0];
  const script = `${functions}
WIRE=${wire}
RECORD_LOGS=${results}/record-stack.log
need_account() { :; }
read_tests() { :; }
compose() { [ "$1" = -f ] && shift 2; [ "$1" = -f ] && shift 2; [ "$1" = -f ] && shift 2; if [ "$1" = logs ]; then [ -n "\${WIRE_DIR:-}" ] || return 1; echo "worker said hello"; fi; return 0; }
wait_for_stack() { :; }
start_replay() { echo replaced >> ${results}/order; }
suite() { :; }
wire_command() { :; }
node() { [ "$1" = scripts/passed-tests.mjs ] && echo e2e/a.spec.ts:3; return 0; }
record --test a.spec.ts:3
`;

  execFileSync("bash", ["-c", script], {
    env: { ...process.env, TMPDIR: temp },
    encoding: "utf8",
    stdio: ["ignore", "pipe", "pipe"],
  });

  assert.equal(readFileSync(join(results, "record-stack.log"), "utf8"), "worker said hello\n");
  assert.equal(readFileSync(join(results, "order"), "utf8"), "replaced\n");
});

test("a record run merges its recordings when the stack's logs cannot be kept", () => {
  const temp = mkdtempSync(join(tmpdir(), "record-temp-"));
  const wire = mkdtempSync(join(tmpdir(), "record-wire-"));
  const logs = mkdtempSync(join(tmpdir(), "record-logs-"));
  const functions = readFileSync("scripts/e2e-wire.sh", "utf8").split('\ncase "${1:-}" in')[0];
  const script = `${functions}
WIRE=${wire}
RECORD_LOGS=${logs}/record-stack.log
need_account() { :; }
read_tests() { :; }
compose() { [ "$1" = -f ] && shift 2; [ "$1" = -f ] && shift 2; [ "$1" = -f ] && shift 2; [ "$1" = logs ] && return 1; return 0; }
wait_for_stack() { :; }
start_replay() { :; }
suite() { :; }
wire_command() { echo merged >> ${logs}/merge; }
node() { [ "$1" = scripts/passed-tests.mjs ] && echo e2e/a.spec.ts:3; return 0; }
record --test a.spec.ts:3
`;

  execFileSync("bash", ["-c", script], {
    env: { ...process.env, TMPDIR: temp },
    encoding: "utf8",
    stdio: ["ignore", "pipe", "pipe"],
  });

  assert.equal(readFileSync(join(logs, "merge"), "utf8"), "merged\n");
});

test("a record run keeps the stack's logs when no test passed", () => {
  const temp = mkdtempSync(join(tmpdir(), "record-temp-"));
  const wire = mkdtempSync(join(tmpdir(), "record-wire-"));
  const logs = mkdtempSync(join(tmpdir(), "record-logs-"));
  const functions = readFileSync("scripts/e2e-wire.sh", "utf8").split('\ncase "${1:-}" in')[0];
  const script = `${functions}
WIRE=${wire}
RECORD_LOGS=${logs}/record-stack.log
need_account() { :; }
read_tests() { :; }
compose() { [ "$1" = -f ] && shift 2; [ "$1" = -f ] && shift 2; [ "$1" = -f ] && shift 2; if [ "$1" = logs ]; then [ -n "\${WIRE_DIR:-}" ] || return 1; echo "the build waited"; fi; return 0; }
wait_for_stack() { :; }
start_replay() { :; }
suite() { :; }
wire_command() { :; }
node() { return 0; }
record --test a.spec.ts:3 || true
`;

  execFileSync("bash", ["-c", script], {
    env: { ...process.env, TMPDIR: temp },
    encoding: "utf8",
    stdio: ["ignore", "pipe", "pipe"],
  });

  assert.equal(readFileSync(join(logs, "record-stack.log"), "utf8"), "the build waited\n");
});
