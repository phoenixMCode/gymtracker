const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const helper = fs.readFileSync(path.join(__dirname, '../../app/static/pointer-drag.js'), 'utf8');
function makeTarget(onRemove) {
  const classes = new Set();
  return {
    classList: {add(...names) { names.forEach(name => classes.add(name)); }, remove(...names) { names.forEach(name => classes.delete(name)); }, contains(name) { return classes.has(name); }},
    style: {}, dataset: {}, attributes: {},
    closest(selector) { return selector === '[data-split-slot]' ? this : null; },
    cloneNode() { return makeTarget(onRemove); },
    getBoundingClientRect() { return {left:5,top:10,width:120,height:80}; },
    setAttribute(name,value) { this.attributes[name]=value; }, removeAttribute(name) { delete this.attributes[name]; },
    querySelectorAll() { return []; }, remove() { onRemove(); }, contains(node) { return node===this; },
  };
}
function makeRig(options={}) {
  const listeners = new Map();
  let ghostCount=0, dropCount=0, cancelReason='', pendingCount=0, ghost, lastPoint;
  const item=makeTarget(()=>{ghostCount--;});
  const doc = {
    nodeType:9, body:{append(node){ghost=node;ghostCount++;}},
    addEventListener(name,fn){const set=listeners.get(name)||new Set();set.add(fn);listeners.set(name,set);},
    removeEventListener(name,fn){listeners.get(name)?.delete(fn);},
    emit(name,event={}){for(const fn of [...(listeners.get(name)||[])])fn({...event,type:name});},
    contains(node){return node===item;},
  };
  let timerId=0; const timers=new Map();
  const frames=new Map(); let frameId=0;
  const order=['A','B'];
  const win={
    setTimeout(fn){const id=++timerId;timers.set(id,fn);return id;}, clearTimeout(id){timers.delete(id);},
    requestAnimationFrame(fn){const id=++frameId;frames.set(id,fn);return id;}, cancelAnimationFrame(id){frames.delete(id);},
  };
  const ctx={window:win,document:doc,Element:item.constructor,getComputedStyle:()=>({borderRadius:'8px',border:'1px solid black',background:'white'})};
  vm.runInNewContext(helper,ctx);
  win.GymPointerDrag.bind(doc,'[data-split-slot]',{
    axis:options.axis, immediate:options.immediate,
    onPendingMove:options.onPendingMove ? (_item,point,event,drag)=>{pendingCount++;return options.onPendingMove(point,event,drag);} : undefined,
    onStart:(_item,drag)=>{drag.originalOrder=[...order];},
    onMove:(_item,point,_event,drag)=>{lastPoint=point;if((options.axis==='vertical' ? point.y : point.x)>10){order.splice(0,2,'B','A');drag.moved=true;}},
    onDrop:()=>{dropCount++;},
    onCancel:(_item,reason,drag)=>{cancelReason=reason;if(drag.dragging&&drag.originalOrder)order.splice(0,2,...drag.originalOrder);},
  });
  const pointer=(x,y,type='touch')=>({target:item,button:0,pointerType:type,pointerId:4,clientX:x,clientY:y,preventDefault(){this.prevented=true;}});
  return {doc,item,win,timers,frames,order,pointer,hold(){for(const fn of [...timers.values()])fn();},move(x=30,y=10){doc.emit('pointermove',pointer(x,y));},up(x=30,y=10){doc.emit('pointerup',pointer(x,y));},cancel(){doc.emit('pointercancel',pointer(30,10));},pinch(){doc.emit('calendar:pinchstart');},lastMove:()=>({x:lastPoint?.x,y:lastPoint?.y,transform:ghost?.style.transform}),stats:()=>({ghostCount,dropCount,cancelReason,pendingCount,frames:frames.size})};
}

test('touch hold creates a ghost and commits a split reorder on drop',()=>{
  const rig=makeRig();
  rig.doc.emit('pointerdown',rig.pointer(0,10));
  rig.hold(); rig.move();
  assert.equal(rig.stats().ghostCount,1);
  assert.deepEqual(rig.order,['B','A']);
  rig.up();
  assert.equal(rig.stats().dropCount,1);
  assert.equal(rig.stats().ghostCount,0);
  assert.equal(rig.stats().frames,0);
});

test('touch movement before the hold scrolls without arming a drag',()=>{
  const rig=makeRig({onPendingMove:()=>true});
  rig.doc.emit('pointerdown',rig.pointer(0,10));
  rig.move(2,24);
  rig.up(2,24);
  assert.equal(rig.stats().pendingCount,1);
  assert.equal(rig.stats().ghostCount,0);
  assert.deepEqual(rig.order,['A','B']);
  assert.equal(rig.stats().dropCount,0);
});

test('pointercancel restores the original split order and stops animation',()=>{
  const rig=makeRig();
  rig.doc.emit('pointerdown',rig.pointer(0,10)); rig.hold(); rig.move();
  rig.cancel();
  assert.deepEqual(rig.order,['A','B']);
  assert.equal(rig.stats().cancelReason,'pointercancel');
  assert.equal(rig.stats().ghostCount,0);
  assert.equal(rig.stats().frames,0);
  assert.equal(rig.stats().dropCount,0);
});

test('pinching during a touch drag cancels without saving a reorder',()=>{
  const rig=makeRig();
  rig.doc.emit('pointerdown',rig.pointer(0,10)); rig.hold(); rig.move();
  rig.pinch(); rig.move(); rig.up();
  assert.deepEqual(rig.order,['A','B']);
  assert.equal(rig.stats().cancelReason,'pinch');
  assert.equal(rig.stats().ghostCount,0);
  assert.equal(rig.stats().frames,0);
  assert.equal(rig.stats().dropCount,0);
});


test('vertical grip ignores horizontal motion and keeps the dragged row in its column',()=>{
  const rig=makeRig({axis:'vertical',immediate:()=>true});
  rig.doc.emit('pointerdown',rig.pointer(40,25));
  assert.equal(rig.timers.size,0);
  rig.move(100,25);
  assert.equal(rig.stats().ghostCount,0);
  rig.move(115,55);
  assert.deepEqual(rig.lastMove(),{x:40,y:55,transform:'translate3d(5px, 40px, 0)'});
  rig.up(115,55);
  assert.equal(rig.stats().dropCount,1);
});
