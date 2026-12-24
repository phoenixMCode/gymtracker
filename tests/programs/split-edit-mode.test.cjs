const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

test('split stays rendered in view mode, permits drag after Edit, and Cancel restores the saved order', async () => {
  const ready = {};
  const events = {};
  const handlers = {};
  const edit = {hidden:false, focus() {}};
  const cancel = {hidden:true, focus() {}};
  const save = {hidden:true};
  const value = {value:'1,2'};
  const status = {textContent:''};
  let fetches = 0;
  const form = {
    dataset: {editing:'false'}, classList:{toggle() {}},
    addEventListener(type, fn) { events[type] = fn; },
    querySelector(selector) {
      return {'[data-split-pattern-list]':list,'[data-split-pattern-value]':value,
        '[data-split-edit-toggle]':edit,'[data-split-cancel]':cancel,
        '[data-split-save]':save,'[data-split-pattern-status]':status}[selector];
    },
    querySelectorAll() { return [cancel, save]; },
  };
  const makeSlot = (token, name) => ({
    dataset:{token}, setAttribute() {},
    querySelector() { return {textContent:name}; },
    closest() { return form; }, classList:{remove() {}},
  });
  const first = makeSlot('1','Upper');
  const second = makeSlot('2','Lower');
  let slots = [first, second];
  const list = {
    dataset:{splitAxis:'vertical'}, addEventListener() {},
    querySelectorAll() { return slots; },
    replaceChildren(...items) { slots = items; },
  };
  const document = {
    querySelectorAll(selector) { return selector === '[data-split-pattern-editor]' ? [form] : []; },
    querySelector() { return null; },
    addEventListener(type, fn) { (ready[type] ??= []).push(fn); },
  };
  const window = {GymPointerDrag:{bind(_root, _selector, actions) { Object.assign(handlers,actions); }}};
  vm.runInNewContext(fs.readFileSync('app/static/split.js','utf8'), {document,window,FormData:class {},fetch:async () => {
    fetches++;
    return {ok:false,status:422,json:async()=>({detail:'Test rejection'})};
  }});
  ready.DOMContentLoaded.forEach(fn => fn());
  const click = (selector, button) => events.click({target:{closest:s => s === selector ? button : null}});
  assert.equal(handlers.accept(first), false);
  assert.deepEqual(slots, [first,second]);
  click('[data-split-edit-toggle]',edit);
  assert.equal(handlers.accept(first), true);
  assert.equal(save.hidden,false);
  slots = [second,first];
  await events.submit({preventDefault() {}});
  assert.equal(fetches,1);
  assert.equal(status.textContent,'Split not saved. Test rejection');
  assert.deepEqual(slots,[second,first]);
  assert.equal(save.disabled,false);
  click('[data-split-cancel]',cancel);
  assert.equal(handlers.accept(first),false);
  assert.deepEqual(slots,[first,second]);
  assert.equal(value.value,'1,2');
  assert.equal(save.hidden,true);
  assert.equal(edit.hidden,false);
});
