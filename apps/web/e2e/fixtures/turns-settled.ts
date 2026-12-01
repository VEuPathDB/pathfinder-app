import type { APIRequestContext, APIResponse, Page, Request } from "@playwright/test";

const TAIL_TIMEOUT_MS = 180_000;
const EVENT_ID = /^id: (\d+)$/gm;
const CONVERSATION_READ = /\/api\/v1\/conversations\/[0-9a-f-]{36}$/;

type Reads = Pick<APIRequestContext, "get">;

async function refused(resp: APIResponse, what: string): Promise<Error> {
  return new Error(`${what} answered ${resp.status()}: ${await resp.text()}`);
}

function lastEventId(stream: string, after: number): number {
  return Math.max(after, ...[...stream.matchAll(EVENT_ID)].map((m) => Number(m[1])));
}

async function untilThreadSettles(
  req: Reads,
  baseURL: string,
  conversationId: string,
): Promise<void> {
  const thread = `${baseURL}/api/v1/conversations/${conversationId}`;
  const snapshot = await req.get(`${thread}/events/snapshot`);
  if (snapshot.status() === 404) return;
  if (!snapshot.ok()) throw await refused(snapshot, `snapshot of ${conversationId}`);
  let cursor = ((await snapshot.json()) as { cursor: number }).cursor;
  for (;;) {
    const tail = await req.get(`${thread}/events?after=${String(cursor)}`, {
      timeout: TAIL_TIMEOUT_MS,
    });
    if (tail.status() === 204 || tail.status() === 404) return;
    if (!tail.ok()) throw await refused(tail, `tail of ${conversationId}`);
    cursor = lastEventId(await tail.text(), cursor);
  }
}

export async function untilNoTurnRuns(
  req: Reads,
  baseURL: string,
  conversationIds: Iterable<string>,
): Promise<void> {
  for (const conversationId of conversationIds) {
    await untilThreadSettles(req, baseURL, conversationId);
  }
}

export function conversationReadsInFlight(page: Pick<Page, "on">): () => number {
  const inFlight = new Set<Request>();
  page.on("request", (request) => {
    if (
      request.method() === "GET" &&
      CONVERSATION_READ.test(new URL(request.url()).pathname)
    )
      inFlight.add(request);
  });
  page.on("requestfinished", (request) => inFlight.delete(request));
  page.on("requestfailed", (request) => inFlight.delete(request));
  return () => inFlight.size;
}
