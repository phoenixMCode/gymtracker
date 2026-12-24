const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const source = fs.readFileSync('app/static/account-context.js', 'utf8');

function setup(account, prior = account) {
  const listeners = {}, redirects = [];
  const values = {'gym-active-account': prior, 'workout-state-1': 'old private draft'};
  const storage = new Proxy({
    getItem: key => values[key] ?? null,
    setItem: (key, value) => { values[key] = value; },
    removeItem: key => { delete values[key]; },
  }, {ownKeys: () => Object.keys(values), getOwnPropertyDescriptor: () => ({configurable:true, enumerable:true})});
  const document = {querySelector: () => ({content:account}), documentElement:{style:{}}};
  const response = {url:'https://gym.test/history', headers:{get: () => account}};
  const window = {fetch:async () => response, addEventListener:(name, fn) => {listeners[name] = fn;}};
  vm.runInNewContext(source, {window, document, localStorage:storage, sessionStorage:storage,
    navigator:{}, location:{origin:'https://gym.test', replace: url => redirects.push(url)}, URL});
  return {listeners, redirects, values, document, response, window};
}

test('account switch removes previous drafts; same account retains them', () => {
  const changed = setup('second', 'first');
  assert.equal(changed.values['workout-state-1'], undefined);
  assert.equal(changed.values['gym-active-account'], 'second');
  assert.equal(setup('first').values['workout-state-1'], 'old private draft');
});

test('other tabs and restored history hide stale content and reload authentication', () => {
  const state = setup('first');
  state.listeners.storage({key:'gym-active-account', newValue:'second'});
  assert.equal(state.document.documentElement.style.visibility, 'hidden');
  assert.deepEqual(state.redirects, ['/login']);
  state.listeners.pageshow({persisted:true});
  assert.deepEqual(state.redirects, ['/login','/login']);
});

test('responses belonging to another account never reach page caches', async () => {
  const state = setup('first');
  state.response.headers.get = () => 'second';
  await assert.rejects(state.window.fetch('/history'), /Account changed/);
  assert.deepEqual(state.redirects, ['/login']);
});

test('login redirects invalidate the retained shell', async () => {
  const state = setup('first');
  state.response.headers.get = () => null;
  state.response.url = 'https://gym.test/login';
  await assert.rejects(state.window.fetch('/history'), /Account changed/);
});

test('local-only dashboard keeps existing storage', () => {
  const state = setup('local');
  assert.equal(state.values['workout-state-1'], 'old private draft');
  assert.deepEqual(state.listeners, {});
});
