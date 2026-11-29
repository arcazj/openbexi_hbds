import assert from 'node:assert/strict';
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

export { assert };
export const ROOT = new URL('../../../', import.meta.url);
export const fixturePath = name => `tests_and_integration/fixtures/functors/${name}.json`;
export const readJSON = path => JSON.parse(readFileSync(new URL(path, ROOT), 'utf8'));
export const fixture = name => readJSON(fixturePath(name));
export async function moduleAt(path) {
  const source = readFileSync(new URL(path, ROOT), 'utf8');
  return import(`data:text/javascript;base64,${Buffer.from(source + `\n//# sourceURL=${path}`).toString('base64')}`);
}
export const structural = await moduleAt('js/hbds_metamodel_queries.js');
export const semantics = await moduleAt('js/hbds_semantics.js');
export const traversal = await moduleAt('js/hbds_functors.js');
export const expectations = fixture('expectations');
export const catalog = readJSON('js/hbds_functor_catalog.json').functors;
export const indexFor = model => structural.buildQueryIndex(structural.createQuerySnapshot(model));
export const freshIndex = () => indexFor(fixture('structural'));
export const query = (index, type, ids, steps) => structural.executeQuery(index, { type, ids, steps });
export const idsOf = result => result.items.map(item => item.id);
export const couple = id => ({ functor: 'COUPLE', parameters: { targetClass: { type: 'class', id } } });
export const caseOf = (id, kind, functors, run, extra = {}) => ({ id, kind, functors, run, ...extra });

export function operationCases(family) {
  return expectations.operations.filter(spec => spec.family === family).flatMap(spec => {
    const call = spec.name === 'COUPLE' ? couple('b') : spec.name;
    const check = (result, selection = 'primary') => {
      assert.equal(result.type, spec.outputType);
      const expected = selection === 'empty' ? (spec.outputType === 'scalar' ? 0 : [])
        : selection === 'singleton' ? expectations.singletons[spec.name]
          : selection === 'all' ? expectations.allInputs[spec.name]
            : spec.outputType === 'scalar' ? spec.value : spec.expectedIds;
      if (spec.outputType === 'scalar') assert.equal(result.value, expected);
      else {
        assert.deepEqual(idsOf(result), expected);
        assert.ok(result.items.every(item => item.type === spec.outputType));
        if (spec.direction) assert.ok(result.items.every(item => item.direction === spec.direction));
      }
    };
    const make = (suffix, kind, run) => caseOf(`F.${spec.name}.${suffix}`, kind, [spec.name], run,
      { fixtures: [fixturePath('structural'), fixturePath('expectations')] });
    return [
      make('behavior.primary', 'behavior', () => check(query(freshIndex(), spec.inputType, spec.ids, [call]))),
      make('boundary.empty', 'boundary', () => check(query(freshIndex(), spec.inputType, [], [call]), 'empty')),
      make('boundary.singleton', 'boundary', () => check(query(freshIndex(), spec.inputType, [spec.ids[0]], [call]), 'singleton')),
      make('boundary.omitted-selection', 'boundary', () => check(query(freshIndex(), spec.inputType, undefined, [call]), 'all')),
      make('boundary.duplicates', 'boundary', () => check(query(freshIndex(), spec.inputType, [...spec.ids, ...spec.ids], [call]))),
      make('rejection.wrong-type', 'rejection', () => {
        if (spec.name === 'CARD') {
          for (const type of Object.keys(structural.QUERY_TYPES)) assert.equal(query(freshIndex(), type, [], ['CARD']).value, 0);
          assert.throws(() => query(freshIndex(), 'scalar', [], ['CARD']), error => error.code === 'INVALID_TYPE');
        } else {
          const wrong = spec.inputType === 'class' ? 'hyperclass' : 'class';
          assert.throws(() => query(freshIndex(), wrong, [], [call]), error => error.code === 'TYPE_MISMATCH' && error.stepIndex === 0);
        }
      }),
      make('rejection.unknown-id', 'rejection', () => assert.throws(
        () => query(freshIndex(), spec.inputType, ['missing'], [call]), error => error.code === 'UNKNOWN_ID')),
      make('rejection.parameters', 'rejection', () => {
        const invalid = spec.name === 'COUPLE' ? 'COUPLE' : { functor: spec.name, parameters: { invented: true } };
        assert.throws(() => query(freshIndex(), spec.inputType, [], [invalid]), error => error.code === 'INVALID_PARAMETERS');
      })
    ];
  });
}

export function caseMetadata(item, script) {
  const { run, ...metadata } = item;
  return { ...metadata, script };
}

export async function runIfMain(url, suite, cases) {
  if (!process.argv[1] || pathToFileURL(resolve(process.argv[1])).href !== url) return;
  const results = [];
  for (const item of cases) {
    const started = performance.now();
    const { run, ...metadata } = item;
    try {
      await run();
      results.push({ ...metadata, status: 'passed', durationMs: Math.round(performance.now() - started) });
    } catch (error) {
      results.push({ ...metadata, status: 'failed', durationMs: Math.round(performance.now() - started),
        error: { name: error.name, message: String(error.message), stack: String(error.stack).slice(0, 6000) } });
      console.error(`FAIL ${item.id}: ${error.message}`);
    }
  }
  const failed = results.filter(item => item.status === 'failed').length;
  const report = { suite, cases: results, summary: { total: results.length, passed: results.length - failed, failed } };
  if (process.env.HBDS_CASE_REPORT) {
    const output = resolve(process.env.HBDS_CASE_REPORT);
    mkdirSync(dirname(output), { recursive: true });
    writeFileSync(output, JSON.stringify(report, null, 2) + '\n');
  }
  console.log(`${failed ? 'FAIL' : 'PASS'} ${suite}: ${results.length - failed}/${results.length} cases`);
  if (failed) process.exitCode = 1;
}
