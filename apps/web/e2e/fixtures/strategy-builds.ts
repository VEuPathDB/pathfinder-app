/**
 * Helpers the strategy feature specs share: a build on a fresh conversation,
 * a one-step strategy stored through the api, and combine assertions.
 */

import type { ConversationResponse } from "@strategist/shared";
import { expect } from "@playwright/test";

import type { ApiClient } from "./api-client";
import { type AstNode, COMBINE_SEARCH_NAME } from "./ast";
import type { ChatPage } from "../pages/chat.page";

interface SeededStrategy {
  conversationId: string;
  rootStepId: string;
}

/** A one-step strategy stored through the api on `siteId`. */
export async function seedStrategy(
  api: ApiClient,
  siteId: string,
): Promise<SeededStrategy> {
  const resp = await api.post("api/v1/conversations", {
    data: {
      name: "Smoke test strategy",
      siteId,
      strategyAst: {
        recordType: "transcript",
        root: {
          searchName: "GenesByText",
          parameters: {
            text_expression: { type: "string", value: "kinase" },
            text_fields: {
              type: "string",
              value: '["primary_key","gene_product"]',
            },
            document_type: { type: "string", value: "gene" },
            max_pvalue: { type: "number", value: 0.5 },
          },
          displayName: "All kinase transcripts",
        },
      },
    },
  });
  expect(resp.status(), `seed ${await resp.text()}`).toBe(201);
  const conversation = (await resp.json()) as ConversationResponse;
  const rootStepId = conversation.rootStepId ?? "";
  expect(rootStepId).not.toBe("");
  return { conversationId: conversation.id, rootStepId };
}

export const PRIVATE_LIST_ID = "330713643";

/** Kinases intersected with a saved list, stored through the api on `siteId`. */
export async function seedStrategyWithAList(
  api: ApiClient,
  siteId: string,
): Promise<SeededStrategy> {
  const resp = await api.post("api/v1/conversations", {
    data: {
      name: "Kinases in a saved list",
      siteId,
      strategyAst: {
        recordType: "transcript",
        root: {
          operator: "INTERSECT",
          primaryInput: {
            searchName: "GeneByLocusTag",
            parameters: {
              ds_gene_ids: { type: "input-dataset", datasetId: PRIVATE_LIST_ID },
            },
            displayName: "Gene set: 3D7 strain gaps",
          },
          secondaryInput: {
            searchName: "GenesByText",
            parameters: {
              text_expression: { type: "string", value: "kinase" },
              text_fields: {
                type: "string",
                value: '["primary_key","gene_product"]',
              },
              document_type: { type: "string", value: "gene" },
              max_pvalue: { type: "number", value: 0.5 },
            },
            displayName: "All kinase transcripts",
          },
        },
      },
    },
  });
  expect(resp.status(), `seed ${await resp.text()}`).toBe(201);
  const conversation = (await resp.json()) as ConversationResponse;
  const rootStepId = conversation.rootStepId ?? "";
  expect(rootStepId).not.toBe("");
  return { conversationId: conversation.id, rootStepId };
}

/** The one node running `searchName`. */
export function nodeBySearch(nodes: readonly AstNode[], searchName: string): AstNode {
  const matches = nodes.filter((node) => node.searchName === searchName);
  expect(matches, `exactly one ${searchName} step`).toHaveLength(1);
  return matches[0] as AstNode;
}

/** The one combine node whose operator is `operator`. */
export function combineWith(nodes: readonly AstNode[], operator: string): AstNode {
  const matches = nodes.filter(
    (node) => node.searchName === COMBINE_SEARCH_NAME && node.operator === operator,
  );
  expect(matches, `exactly one ${operator} combine`).toHaveLength(1);
  return matches[0] as AstNode;
}

/** Build one arc on a fresh conversation of the site, and return its id. */
export async function buildOn(
  chatPage: ChatPage,
  siteId: string,
  message: string,
): Promise<string> {
  await chatPage.startOn(siteId);
  await chatPage.sendAndSettle(message);
  const id = chatPage.lastStrategyId;
  if (id === null) throw new Error("the conversation has no id");
  return id;
}
