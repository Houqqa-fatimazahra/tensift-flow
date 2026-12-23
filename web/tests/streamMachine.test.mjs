// Tests de la logique du module Streaming (sans navigateur) : npm test
import { test } from "node:test";
import assert from "node:assert/strict";

import { buildBatches, createInitialState, selectStreamView, streamReducer } from "../src/features/streaming/model/streamMachine.js";
import { streamingService } from "../src/services/index.js";
import { toPipelineStatuses } from "../src/features/streaming/model/pipelineStatuses.js";

const source = await streamingService.source();
const batches = buildBatches(source.days);
const tick = (state, n = 1) => {
  for (let i = 0; i < n; i += 1) state = streamReducer(state, { type: "TICK", totalBatches: batches.length });
  return state;
};

test("la source couvre le 1er août au 30 novembre 2026", () => {
  assert.equal(source.days.length, 122);
  assert.equal(source.days.at(-1).date, "2026-11-30");
  assert.equal(batches.length, 122);
});

test("un batch terminé après ses 3 phases", () => {
  const state = tick(streamReducer(createInitialState(), { type: "PLAY" }), 3);
  const view = selectStreamView(state, batches);
  assert.equal(view.completedBatches, 1);
  assert.equal(view.rowsProcessed, 5);
  assert.equal(view.lastProcessedDay, "2026-08-01");
});

test("la pause fige le flux et le rail", () => {
  let state = tick(streamReducer(createInitialState(), { type: "PLAY" }), 4);
  state = tick(streamReducer(state, { type: "PAUSE" }), 5);
  assert.equal(state.phase, 1);
  assert.equal(toPipelineStatuses(state.status, state.phase, 1).streaming, "paused");
});

test("après Stop, la relance reprend au dernier batch terminé", () => {
  let state = tick(streamReducer(createInitialState(), { type: "PLAY" }), 4);
  state = streamReducer(state, { type: "STOP" });
  state = streamReducer(state, { type: "PLAY" });
  assert.equal(state.batchIndex, 1);
  assert.equal(state.phase, 0);
});

test("fin du flux : 610 lignes, plus de batch courant", () => {
  const state = tick(streamReducer(createInitialState(), { type: "PLAY" }), 3 * 122);
  const view = selectStreamView(state, batches);
  assert.equal(view.status, "finished");
  assert.equal(view.rowsProcessed, 610);
  assert.equal(view.currentBatch, null);
});
