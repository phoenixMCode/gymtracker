const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');

test('notifications follow lift changes and preserve the finish guard', async () => {
  const listeners = {};
  const listen = (type, fn) => (listeners[type] ||= []).push(fn);
  const panel = {isConnected: true, dataset: {sessionId: '7', sessionName: 'Upper'}};
  const button = {addEventListener: (type, fn) => { button.click = fn; }};
  const status = {};
  const input = {value: '10'};
  const title = {textContent: 'Bench press'};
  const completion = {action: '/sessions/7/complete', querySelector: () => ({})};
  let shown = [], closed = 0, requests = 0, destination;
  const reg = {showNotification: async (name, options) => shown.push({name, ...options}),
    getNotifications: async () => [{close: () => closed++}]};
  const document = {
    addEventListener: listen, hidden: false,
    getElementById: id => id.endsWith('toggle') ? button : status,
    querySelector: selector => selector === '.workout-notification' ? panel :
      selector.includes('data-set-form') ? input : selector.includes('data-current-exercise-name') ? title : completion
  };
  const Notification = {permission: 'default', requestPermission: async () => {
    Notification.permission = 'granted'; return 'granted';
  }};
  const window = {isSecureContext: true, Notification, location: {assign: url => { destination = url; }}};
  vm.runInNewContext(fs.readFileSync('app/static/workout-notification.js', 'utf8'), {
    document, window, Notification, navigator: {serviceWorker: {register: async () => reg}},
    localStorage: {getItem: () => null, setItem() {}}, setTimeout, clearTimeout, URL,
    FormData: class {}, fetch: async () => { requests++; return {ok: true, redirected: true, url: 'https://workout.example/history'}; }
  });
  listeners.DOMContentLoaded[0]();
  await new Promise(resolve => setTimeout(resolve, 5));
  assert.equal(shown.length, 0, 'permission must be opt-in');
  await button.click();
  assert.equal(shown.at(-1).data.exerciseId, '10');
  input.value = '11'; title.textContent = 'Row';
  await listeners['workout:lift-changed'][0]();
  assert.equal(shown.at(-1).body, 'Current lift: Row\nTap to return to your workout');
  await listeners.submit[0]({target: completion, defaultPrevented: true});
  assert.equal(requests, 0, 'unsaved/pending set guard must prevent finishing');
  await listeners.submit[0]({target: completion, defaultPrevented: false, preventDefault() {}});
  assert.equal(requests, 1);
  assert.equal(closed, 1);
  assert.equal(destination, 'https://workout.example/history');
});
