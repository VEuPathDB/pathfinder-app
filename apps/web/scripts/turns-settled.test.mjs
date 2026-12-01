import { test } from "node:test";
import assert from "node:assert/strict";
import { EventEmitter } from "node:events";

import {
  conversationReadsInFlight,
  untilNoTurnRuns,
} from "../e2e/fixtures/turns-settled.ts";

const BASE = "http://web.test/strategist";

function answer(status, body = "") {
  return {
    status: () => status,
    ok: () => status >= 200 && status < 300,
    json: async () => JSON.parse(body),
    text: async () => body,
  };
}

function server(routes) {
  const asked = [];
  return {
    asked,
    get: async (url) => {
      const path = url.slice(BASE.length);
      asked.push(path);
      const queue = routes[path];
      if (queue === undefined || queue.length === 0) {
        throw new Error(`unexpected read ${path}`);
      }
      return queue.shift();
    },
  };
}

test("a running turn is read to its end and then nothing runs", async () => {
  const req = server({
    "/api/v1/conversations/c1/events/snapshot": [
      answer(200, '{"chunks":[],"cursor":5}'),
    ],
    "/api/v1/conversations/c1/events?after=5": [
      answer(200, "id: 6\ndata: {}\n\nid: 9\ndata: [DONE]\n\n"),
    ],
    "/api/v1/conversations/c1/events?after=9": [answer(204)],
  });

  await untilNoTurnRuns(req, BASE, ["c1"]);

  assert.deepEqual(req.asked, [
    "/api/v1/conversations/c1/events/snapshot",
    "/api/v1/conversations/c1/events?after=5",
    "/api/v1/conversations/c1/events?after=9",
  ]);
});

test("a thread with nothing in flight is read once", async () => {
  const req = server({
    "/api/v1/conversations/c1/events/snapshot": [
      answer(200, '{"chunks":[],"cursor":3}'),
    ],
    "/api/v1/conversations/c1/events?after=3": [answer(204)],
    "/api/v1/conversations/c2/events/snapshot": [answer(404)],
  });

  await untilNoTurnRuns(req, BASE, ["c1", "c2"]);

  assert.deepEqual(req.asked, [
    "/api/v1/conversations/c1/events/snapshot",
    "/api/v1/conversations/c1/events?after=3",
    "/api/v1/conversations/c2/events/snapshot",
  ]);
});

test("a tail the api refuses fails with its status", async () => {
  const req = server({
    "/api/v1/conversations/c1/events/snapshot": [
      answer(200, '{"chunks":[],"cursor":0}'),
    ],
    "/api/v1/conversations/c1/events?after=0": [answer(500, "down")],
  });

  await assert.rejects(untilNoTurnRuns(req, BASE, ["c1"]), /c1 answered 500: down/);
});

const THREAD = `${BASE}/api/v1/conversations/0b6f3c1e-5d2a-4f7b-9c8e-1a2b3c4d5e6f`;

function sent(method, url) {
  return { method: () => method, url: () => url };
}

test("a conversation read counts from its send until its answer", () => {
  const page = new EventEmitter();
  const inFlight = conversationReadsInFlight(page);
  const read = sent("GET", THREAD);

  page.emit("request", read);
  page.emit("request", sent("GET", `${THREAD}/events?after=3`));
  page.emit("request", sent("PATCH", THREAD));
  page.emit("request", sent("GET", `${BASE}/api/v1/conversations`));
  assert.equal(inFlight(), 1);

  page.emit("requestfinished", read);
  assert.equal(inFlight(), 0);
});

test("a conversation read that fails is no longer in flight", () => {
  const page = new EventEmitter();
  const inFlight = conversationReadsInFlight(page);
  const first = sent("GET", THREAD);
  const second = sent("GET", `${THREAD}?siteId=plasmodb`);

  page.emit("request", first);
  page.emit("request", second);
  assert.equal(inFlight(), 2);

  page.emit("requestfailed", first);
  assert.equal(inFlight(), 1);
});
