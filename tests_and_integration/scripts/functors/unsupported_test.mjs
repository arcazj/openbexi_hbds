import { assert, catalog, structural, freshIndex, query, caseOf, runIfMain, expectations, fixturePath } from './_support.mjs';
const supported = new Set(expectations.operations.map(item => item.name));
export const cases = catalog.filter(item => !supported.has(item.name)).map(entry => caseOf(
  `F.${entry.name}.rejection.unsupported`, 'rejection', [entry.name], () => {
    const index = freshIndex();
    assert.equal(structural.functorCapability(entry.name, index).supported, false);
    // The valid native prefix proves rejection at the capability gate, not an
    // unrelated unknown-type/ID error for a TAD the native adapter cannot express.
    for (const ids of [[], ['a']]) assert.throws(
      () => query(index, 'class', ids, [entry.name]),
      error => error.code === 'UNSUPPORTED_FUNCTOR' && error.stepIndex === 0 && error.message.includes(entry.name));
    for (const type of Object.keys(structural.QUERY_TYPES)) {
      assert.equal(structural.availableQuerySteps(type, index, catalog).some(item => item.name === entry.name), false);
    }
  }, { runtimeStatus: 'unsupported', behavioralCoverage: 'not-implemented', fixtures: [fixturePath('structural')] }
));
await runIfMain(import.meta.url, 'functors.unsupported', cases);
