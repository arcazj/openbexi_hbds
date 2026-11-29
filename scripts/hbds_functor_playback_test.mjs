import assert from 'node:assert/strict';
import { createFunctorPlayback } from '../js/hbds_functor_playback.js';

function deferred() {
  let resolve;
  const promise = new Promise(finish => { resolve = finish; });
  return { promise, resolve };
}
const timers = new Map(), queries = [], visible = [];
const waiting = new Map();
let token = 0, state;
const clock = {
  setTimeout(callback, delay) {
    assert.equal(delay, 10000);
    assert.equal(timers.size, 0);
    timers.set(++token, callback);
    return token;
  },
  clearTimeout(id) { timers.delete(id); }
};
const pendingPaint = deferred();
const player = createFunctorPlayback({
  clock, change: next => { state = next; },
  load(page, signal) {
    queries.push(page);
    if (waiting.has(page)) return waiting.get(page).promise;
    if (page === 1) throw new Error('Missing expected object');
    signal.throwIfAborted();
    return Promise.resolve({pass:true});
  },
  async present(page, result, signal) {
    if (page === 0) await pendingPaint.promise;
    if (!signal.aborted) visible.push([page,result]);
  }
});
const settle = () => new Promise(resolve => setImmediate(resolve));
const advance = async () => {
  const [id, cb] = timers.entries().next().value;
  timers.delete(id); cb(); await settle();
};

const opening = player.start(4);
await settle();
assert.equal(timers.size, 0, 'Dwell must wait for the diagram');
assert.equal(state.checked, 0);
pendingPaint.resolve(); await opening;
const staleCallback = [...timers.values()][0];
player.pause(); player.resume(); staleCallback(); await settle();
assert.equal(state.page, 0, 'A canceled callback must not advance a resumed page');
assert.equal(timers.size, 1);

waiting.set(2,deferred());
const obsolete = player.jump(2);
assert.equal(timers.size, 0);
await player.jump(3);
waiting.get(2).resolve({pass:true}); await obsolete;
assert.deepEqual(visible.map(([page])=>page),[0,3]);
assert.equal(state.checked,2);
waiting.delete(2);
player.resume(); await advance();
assert.equal(state.page,1);
assert.deepEqual(state.failures,[1]);
assert.deepEqual([...state.outcomes],[[0,true],[3,true],[1,false]]);
await advance(); await advance();
assert.equal(state.mode,'complete');
assert.equal(state.checked,4);
assert.equal(timers.size,0);
const queryCount = queries.length;
await player.jump(1);
assert.equal(queries.length, queryCount);
assert.equal(visible.at(-1)[1].error,'Missing expected object');

waiting.set(0,deferred());
const oldRun = player.start(2);
player.stop();
waiting.get(0).resolve({pass:true}); await oldRun;
assert.equal(state.mode,'idle');
assert.equal(timers.size,0);
assert.equal(state.checked,0);
assert.equal(state.outcomes.size,0);
console.log('PASS ready-to-display timing, stale loads and timers, wraparound, failure review and stop.');
