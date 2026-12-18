const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const source = fs.readFileSync('app/static/workout-worker.js', 'utf8');

test('notification opens the selected workout and lift on the same origin', async () => {
  let click, opened, closed = false, pending;
  const self = {location: {origin: 'https://workout.example'},
    addEventListener: (type, callback) => { if (type === 'notificationclick') click = callback; },
    clients: {matchAll: async () => [], openWindow: async url => { opened = url; }}};
  vm.runInNewContext(source, {self, URL});
  click({notification: {data: {sessionId: '12', exerciseId: '34'}, close: () => { closed = true; }}, waitUntil: promise => { pending = promise; }});
  await pending;
  assert.equal(opened, 'https://workout.example/?session_id=12&exercise_id=34#log-set');
  assert.equal(closed, true);
  opened = undefined;
  click({notification: {data: {sessionId: 'https://evil.example'}, close() {}}, waitUntil() {}});
  assert.equal(opened, undefined);
});
