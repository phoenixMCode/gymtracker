const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const source = fs.readFileSync('app/static/workout-notification.js', 'utf8');

function device() {
  const storage = new Map();
  const state = {shown: [], active: [], closed: 0, requests: 0, fail: false};
  state.storage = storage;
  state.reg = {
    showNotification: async (name, options) => {
      if (state.fail) throw new Error('Delivery failed');
      state.shown.push({name, ...options});
      state.active = [{data: options.data, close: () => { state.closed++; state.active = []; }}];
    },
    getNotifications: async () => state.active
  };
  return state;
}

async function page(state, id = '7') {
  const listeners = {};
  const listen = (type, fn) => (listeners[type] ||= []).push(fn);
  const panel = {isConnected: true, dataset: {sessionId: id, sessionName: 'Upper'}};
  const button = {addEventListener: (type, fn) => { button.click = fn; }};
  const status = {};
  const input = {value: '10'};
  const title = {textContent: 'Bench press'};
  const completion = {action: `/sessions/${id}/complete`, querySelector: () => ({})};
  const document = {
    addEventListener: listen, hidden: false,
    getElementById: id => id.endsWith('toggle') ? button : status,
    querySelector: selector => selector === '.workout-notification' ? panel :
      selector.includes('data-set-form') ? input : selector.includes('data-current-exercise-name') ? title : completion
  };
  const Notification = {permission: state.storage.get('workout-notifications-enabled') === 'true' ? 'granted' : 'default',
    requestPermission: async () => { Notification.permission = 'granted'; return 'granted'; }};
  const window = {isSecureContext: true, Notification, location: {assign: url => { state.destination = url; }}};
  vm.runInNewContext(source, {
    document, window, Notification, navigator: {serviceWorker: {register: async () => state.reg}},
    localStorage: {getItem: key => state.storage.get(key), setItem: (key, value) => state.storage.set(key, value)},
    setTimeout, clearTimeout, URL, FormData: class {},
    fetch: async () => { state.requests++; return {ok: true, redirected: true, url: 'https://workout.example/history'}; }
  });
  listeners.DOMContentLoaded[0]();
  await new Promise(resolve => setTimeout(resolve, 5));
  return {listeners, panel, button, status, input, title, completion};
}

test('notifications follow lift changes and preserve the finish guard', async () => {
  const state = device();
  const p = await page(state);
  assert.equal(state.shown.length, 0, 'permission must be opt-in');
  await p.button.click();
  assert.equal(state.shown.at(-1).data.exerciseId, '10');
  p.input.value = '11'; p.title.textContent = 'Row';
  await p.listeners['workout:lift-changed'][0]();
  assert.equal(state.shown.at(-1).body, 'Current lift: Row\nTap to return to your workout');
  await p.listeners.submit[0]({target: p.completion, defaultPrevented: true});
  assert.equal(state.requests, 0);
  await p.listeners.submit[0]({target: p.completion, defaultPrevented: false, preventDefault() {}});
  assert.equal(state.requests, 1);
  assert.equal(state.closed, 1);
  assert.equal(state.destination, 'https://workout.example/history');
});

test('reopening, returning to foreground and duplicate events do not resend', async () => {
  const state = device();
  const p = await page(state);
  await p.button.click();
  await Promise.all([p.listeners['workout:lift-changed'][0](), p.listeners['workout:lift-changed'][0]()]);
  p.listeners.visibilitychange[0]();
  await new Promise(resolve => setTimeout(resolve, 5));
  p.panel.isConnected = false;
  await page(state);
  assert.equal(state.shown.length, 1);
});

test('opened or dismissed notification stays gone until explicit enable or a new workout', async () => {
  const state = device();
  const p = await page(state);
  await p.button.click();
  state.active = []; // Both tap and dismissal remove the system notification.
  p.input.value = '11';
  await p.listeners['workout:lift-changed'][0]({type: 'workout:lift-changed'});
  assert.equal(state.shown.length, 1);
  p.panel.isConnected = false;
  const reopened = await page(state);
  assert.equal(state.shown.length, 1, 'persisted delivery marker prevents repeat after reload');
  await reopened.button.click(); // Turn off.
  await reopened.button.click(); // Explicit request to show again.
  assert.equal(state.shown.length, 2);
  reopened.panel.isConnected = false;
  await page(state, '8');
  assert.equal(state.shown.length, 3, 'a new workout gets its own notification');
});

test('existing notification is adopted and failed delivery can retry', async () => {
  const state = device();
  state.storage.set('workout-notifications-enabled', 'true');
  state.active = [{data: {sessionId: '7', exerciseId: '10'}, close() {}}];
  const p = await page(state);
  assert.equal(state.shown.length, 0);
  assert.equal(state.storage.get('workout-notification-sent-7'), 'true');
  p.panel.isConnected = false;
  state.active = [];
  state.fail = true;
  const next = await page(state, '8');
  assert.equal(state.storage.has('workout-notification-sent-8'), false);
  state.fail = false;
  await next.listeners['workout:lift-changed'][0]();
  assert.equal(state.shown.length, 1);
});
