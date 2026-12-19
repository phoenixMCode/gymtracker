const test=require('node:test');
const path=require('node:path');
const vm=require('node:vm');
const fs=require('node:fs');
const assert=require('node:assert/strict');
const js=fs.readFileSync(path.join(__dirname,'../app/static/pointer-drag.js'),'utf8');

class FakeElement {
  constructor(onRemove=()=>{}) { this.classes=new Set(); this.style={}; this.dataset={}; this.onRemove=onRemove; this.attributes={}; this.classList={add:(...x)=>x.forEach(v=>this.classes.add(v)),remove:(...x)=>x.forEach(v=>this.classes.delete(v)),contains:x=>this.classes.has(x)}; }
  closest(selector) { return selector==='[data-calendar-drag]'?this:null; }
  cloneNode() { return new FakeElement(this.onRemove); }
  getBoundingClientRect() { return {width:90,height:60}; }
  setAttribute(k,v) { this.attributes[k]=v; }
  removeAttribute(k) { delete this.attributes[k]; }
  querySelectorAll() { return []; }
  remove() { this.onRemove(); }
}
function rig() {
  const handlers=new Map(); let ghosts=0, frame=0, posts=0, scroll=0, timerId=0;
  const timers=new Map(), frames=new Map();
  const card=new FakeElement(()=>ghosts--);
  card.dataset={originDate:'2026-12-19',calendarDrag:'one',position:'2'};
  const document={nodeType:9,body:{append(){ghosts++;}},contains:node=>node===card,
    addEventListener(n,f){const s=handlers.get(n)||new Set();s.add(f);handlers.set(n,s);},
    removeEventListener(n,f){handlers.get(n)?.delete(f);},
    emit(n,e={}){for(const f of [...(handlers.get(n)||[])])f({...e,type:n});}};
  const window={setTimeout(f){const id=++timerId;timers.set(id,f);return id;},clearTimeout(id){timers.delete(id);},requestAnimationFrame(f){const id=++frame;frames.set(id,f);return id;},cancelAnimationFrame(id){frames.delete(id);}};
  vm.runInNewContext(js,{window,document,Element:FakeElement,getComputedStyle:()=>({borderRadius:'8px',border:'1px solid',background:'white'})});
  window.GymPointerDrag.bind(document,'[data-calendar-drag]',{
    autoScroll:()=>{scroll++;},
    onMove:()=>{},
    onDrop:()=>{posts++;},
  });
  const pointer=(x=0)=>({target:card,pointerType:'touch',pointerId:9,button:0,clientX:x,clientY:100,preventDefault(){}});
  return {document,timers,frames,pointer,hold(){[...timers.values()].forEach(f=>f());},move(x=20){document.emit('pointermove',pointer(x));},finish(){document.emit('pointerup',pointer(20));},pinch(){document.emit('calendar:pinchstart');},stats:()=>({ghosts,frames:frames.size,posts,scroll})};
}

test('shared pointer engine cancels calendar drag on pinch without autoscroll or POST',()=>{
  const e=rig();
  e.document.emit('pointerdown',e.pointer()); e.hold(); e.move();
  assert.equal(e.stats().ghosts,1); assert.equal(e.stats().frames,1);
  e.pinch(); e.move(); e.finish();
  assert.deepEqual(e.stats(),{ghosts:0,frames:0,posts:0,scroll:0});
});
