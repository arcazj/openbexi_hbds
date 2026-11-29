// A page earns one check only after its result has been presented. The dwell belongs
// to the visible page, including a cached page the reader has chosen to resume.
export function createFunctorPlayback({ load, present, change, clock = globalThis, dwell = 10000 }) {
  const checked = new Map();
  let count = 0, page = 0, mode = 'idle', ready = false, timer, request, timerVersion = 0;

  function notify() {
    change({ mode, page, count, ready, checked: checked.size, outcomes:new Map(Array.from(checked, ([i,r])=>[i,r.pass])),
      failures: [...checked].filter(([, result]) => !result.pass).map(([index]) => index) });
  }
  function disarm() { ++timerVersion; clock.clearTimeout(timer); timer = undefined; }
  function arm() {
    disarm();
    if (mode !== 'playing' || !ready) return;
    const version = timerVersion;
    timer = clock.setTimeout(() => {
      if (version !== timerVersion || mode !== 'playing') return;
      for (let n = 1; n <= count; n++) {
        const next = (page + n) % count;
        if (!checked.has(next)) { display(next); return; }
      }
      mode = 'complete'; notify();
    }, dwell);
  }
  async function display(index) {
    disarm(); request?.abort();
    const current = new AbortController(), { signal } = current;
    request = current; page = index; ready = false; notify();
    let result;
    try {
      result = checked.get(index) || await load(index, signal);
      if (signal.aborted) return;
      await present(index, result, signal);
    } catch (error) {
      if (signal.aborted) return;
      result = { pass: false, error: error.message || String(error), fatal: error.code === 'revision_conflict' };
      await present(index, result, signal);
    }
    if (signal.aborted) return;
    if (result.fatal) { mode = 'invalid'; notify(); return; }
    checked.set(index, result); ready = true;
    if (mode === 'paused' && checked.size === count) mode = 'complete';
    notify(); arm();
  }
  function pause() {
    if (mode === 'playing') { disarm(); mode = 'paused'; notify(); }
  }
  function stop() {
    disarm(); request?.abort(); request = null; checked.clear();
    count = page = 0; ready = false; mode = 'idle'; notify();
  }
  return {
    start(total) { stop(); if (total > 0) { count = total; mode = 'playing'; return display(0); } },
    pause,
    resume() { if (mode === 'paused') { mode = 'playing'; notify(); arm(); } },
    jump(index) {
      if (!['playing','paused','complete'].includes(mode) || !Number.isInteger(index) || index < 0 || index >= count) return;
      pause();
      if (index !== page) return display(index);
    },
    invalidate() { disarm(); request?.abort(); ready = false; mode = 'invalid'; notify(); },
    stop
  };
}
