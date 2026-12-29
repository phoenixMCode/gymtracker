const test = require('node:test');
const assert = require('node:assert/strict');
const {matches, normalize} = require('../../app/static/exercise-search.js');

test('search matches case, accents, whitespace and multiple terms', () => {
  assert.equal(normalize('  Élévation  '), 'elevation');
  assert.equal(matches('Dumbbell Incline Press Chest', 'CHEST press'), true);
  assert.equal(matches('Dumbbell Incline Press Chest', 'barbell'), false);
  assert.equal(matches('Élévation latérale', 'elevation laterale'), true);
  assert.equal(matches('Bench Press', ''), true);
});
