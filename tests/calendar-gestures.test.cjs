
const test=require('node:test'),path=require('node:path');
const vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict');
const js=fs.readFileSync(path.join(__dirname,'../app/static/calendar.js'),'utf8');
function rig(type='touch',mode='one',serverOK=true){
 const listeners=()=>{let m={};return {addEventListener(n,f){(m[n]??=new Set()).add(f)},removeEventListener(n,f){m[n]?.delete(f)},emit(n,e={}){for(const f of [...(m[n]||[])])f({...e,type:n})},dispatchEvent(e){this.emit(e.type,e)}}};
 const cls=()=>{const s=new Set();return {add:x=>s.add(x),remove:x=>s.delete(x),contains:x=>s.has(x)}};
 const status={textContent:''}, rail={...listeners(),classList:cls(),replaceWith(){swaps++}}, day={classList:cls(),dataset:{date:'2026-12-20'}}, card={...listeners(),dataset:{originDate:'2026-12-19',calendarDrag:mode,position:'2'},classList:cls(),getBoundingClientRect:()=>({width:90,height:60}),cloneNode:()=>({style:{},classList:cls(),removeAttribute(){},remove(){ghosts--}})};
 day.closest=()=>day;
 let ghosts=0, timers=new Map(), lastTimer=0, posts=0, swaps=0, live=false, target=day;
 const form={action:'/move',elements:{mode:{},position:{},target_date:{}}};
 const document={...listeners(),body:{append(){ghosts++}},querySelectorAll:q=>q==='#calendar-week'?[rail]:q==='[data-calendar-drag]'?[card]:q.includes('is-drop-target')?[day]:[],querySelector:()=>null,importNode:x=>x,getElementById:id=>({'calendar-drop-form':form,'calendar-move-status':status,'calendar-week':rail})[id],elementFromPoint:()=>target};
 const window={setTimeout(f){timers.set(++lastTimer,f);return lastTimer},clearTimeout(id){timers.delete(id)},requestAnimationFrame(){live=true;return 1},cancelAnimationFrame(){live=false},dispatchEvent(){}};
 const ace={document,window,Event:class{constructor(type){this.type=type}},CustomEvent:class{constructor(type){this.type=type}},getComputedStyle:()=>({}),FormData:class{},DOMParser:class{parseFromString(){return {getElementById:()=>({}),querySelector:()=>null}}},fetch:async()=>{posts++;return {ok:serverOK,url:'http://example.test/move',status:serverOK?200:400,text:async()=>'<main></main>'}},URL,location:{origin:'http://example.test'},console:{error(){}}};
 vm.runInNewContext(js,ace);document.emit('DOMContentLoaded');
 let p=(x=0)=>({pointerType:type,pointerId:1,button:0,clientX:x,clientY:100,preventDefault(){}});
 card.emit('pointerdown',p());
 return {hold(){[...timers.values()].forEach(f=>f())},move(x=20){document.emit('pointermove',p(x))},finish(){document.emit('pointerup',p(20))},cancel(){document.emit('pointercancel',p(20))},pinch(){rail.emit('touchstart',{touches:[{},{}]})},day,form,status,ghosts:()=>ghosts,posts:()=>posts,swaps:()=>swaps,live:()=>live,outside(){target=null}};
}
test('pinch cancels an active calendar drag without scrolling or posting', () => {
 const e = rig();
 e.hold(); e.move();
 assert.equal(e.ghosts(),1); assert.equal(e.live(),true);
 e.pinch();
 assert.equal(e.ghosts(),0); assert.equal(e.live(),false);
 e.move(); e.finish();
 assert.deepEqual([e.ghosts(),e.live(),e.posts()],[0,false,0]);
});
