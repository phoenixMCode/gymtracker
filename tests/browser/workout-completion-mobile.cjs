// Run against a disposable local preview with DISPOSABLE_PREVIEW=1.
// Seed a fresh active session containing QA Bench Press (one planned set) and
// QA Row (extra exercise) only. Set PREVIEW_SESSION_ID to the resulting ID.
// This test intentionally saves a set and finishes the disposable workout.
const {spawn} = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
if (process.env.DISPOSABLE_PREVIEW !== '1') throw Error('Disposable preview required');
const origin = process.env.PREVIEW_URL || 'http://127.0.0.1:18775';
if (!['localhost','127.0.0.1'].includes(new URL(origin).hostname)) throw Error('Local preview required');
const chrome = spawn(process.env.CHROME_PATH || 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe', [
  '--headless=new','--disable-gpu','--disable-background-networking','--no-first-run',
  '--remote-debugging-port=18776','--user-data-dir='+path.resolve('work/completion-chrome-profile-' + process.pid),'about:blank'
], {stdio:'ignore'});
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
(async () => {
  let ws;
  try {
    let target;
    for (let i=0;i<80;i++) {
      try { target = (await (await fetch('http://127.0.0.1:18776/json/list')).json()).find(t=>t.type==='page'); if(target) break; } catch {}
      await pause(150);
    }
    assert.ok(target, 'Chrome debugging endpoint');
    ws = new WebSocket(target.webSocketDebuggerUrl);
    await new Promise((resolve,reject)=>{ws.onopen=resolve;ws.onerror=reject;});
    let id=0; const pending=new Map();
    ws.onmessage=event=>{const msg=JSON.parse(event.data);if(msg.id && pending.has(msg.id)){
      const [resolve,reject]=pending.get(msg.id);pending.delete(msg.id);msg.error?reject(Error(msg.error.message)):resolve(msg.result);
    }};
    const send=(method,params={})=>new Promise((resolve,reject)=>{const n=++id;pending.set(n,[resolve,reject]);ws.send(JSON.stringify({id:n,method,params}));});
    const evaluate=async expression=>{
      const result=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});
      if(result.exceptionDetails) throw Error(result.exceptionDetails.text);
      return result.result.value;
    };
    const wait=async expression=>{
      for(let i=0;i<100;i++){try{if(await evaluate(expression))return;}catch{} await pause(100);}
      throw Error('Timed out: '+expression);
    };
    await send('Page.enable');
    await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
    await send('Emulation.setTouchEmulationEnabled',{enabled:true});
    const visit=async (url,selector)=>{
      await send('Page.navigate',{url:origin+url});
      await wait("document.readyState==='complete' && !!document.querySelector("+JSON.stringify(selector)+") && getComputedStyle(document.querySelector('.shell')).paddingLeft !== '0px'");
      assert.equal(await evaluate('document.documentElement.scrollWidth <= innerWidth'),true,url+' horizontal overflow');
    };
    const shot=async name=>{
      fs.mkdirSync('work',{recursive:true});
      const data=await send('Page.captureScreenshot',{format:'png'});
      fs.writeFileSync(path.resolve('work/'+name+'.png'),Buffer.from(data.data,'base64'));
    };

    const sessionId = process.env.PREVIEW_SESSION_ID || '1';
    const primary = "document.querySelector('[data-save-button]')";
    const secondary = "document.querySelector('[data-complete-exercise]')";
    const status = "document.querySelector('[data-set-status]')";
    const current = "document.querySelector('#exercise_id').value";
    const click = async selector => evaluate("document.querySelector("+JSON.stringify(selector)+").click()");
    await visit('/?session_id='+sessionId, '[data-save-button]');
    await wait(primary+".textContent==='Save Set' && "+current+" !== ''");
    const ids=await evaluate("[...document.querySelectorAll('[data-exercise-card]')].map(e=>e.dataset.exerciseId)");
    assert.equal(ids.length,2,'Fixture must have one planned and one extra exercise');
    assert.deepEqual(await evaluate("[...document.querySelectorAll('[data-exercise-card]')].map(e=>e.dataset.exerciseName)"), ['QA Bench Press','QA Row'], 'Refusing to modify a non-QA workout');
    for (const [width,height] of [[390,844],[375,667],[320,568]]) {
      await send('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:true});
      const bounds=await evaluate(`(() => {
        const a=${primary}, b=${secondary}, ar=a.getBoundingClientRect(),br=b.getBoundingClientRect();
        return {a:ar.width,b:br.width,heightA:ar.height,heightB:br.height,
          left:ar.left,right:br.right,w:innerWidth,t:a.scrollWidth<=a.clientWidth+1&&b.scrollWidth<=b.clientWidth+1,
          nav:document.querySelector('.tabs').getBoundingClientRect().top,bottom:ar.bottom};
      })()`);
      assert.ok(Math.abs(bounds.a/(bounds.a+bounds.b)-0.75)<0.015,JSON.stringify(bounds));
      assert.ok(bounds.heightA>=44 && bounds.heightB>=44 && bounds.left>=0 && bounds.right<=bounds.w && bounds.t && bounds.bottom<=bounds.nav+1, JSON.stringify(bounds));
    }
    await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
    await shot('sticky-workout-actions');
    // An unsaved draft must not disappear when the user marks the exercise complete.
    await evaluate("(()=>{const r=document.querySelector('#reps');r.value='7';r.dispatchEvent(new Event('input',{bubbles:true}));})()");
    await click('[data-complete-exercise]');
    assert.match(await evaluate(status+'.textContent'),/Save or discard/);
    assert.equal(await evaluate(secondary+".getAttribute('aria-pressed')"),'false');
    await click('[data-save-button]');
    await wait(status+".textContent.includes('Set saved.')");
    assert.equal(await evaluate(current),ids[0]);
    assert.equal(await evaluate(primary+".textContent"),'Save Set');
    // Server error leaves the completion state and current exercise unchanged.
    await evaluate("window.originalFetch = window.fetch;window.fetch=(url,opts)=>String(url).endsWith('/completion')?Promise.resolve(new Response('{}',{status:503})):window.originalFetch(url,opts)");
    await click('[data-complete-exercise]');
    await wait(status+".textContent.includes('Could not confirm')");
    assert.equal(await evaluate(secondary+".getAttribute('aria-pressed')"),'false');
    assert.equal(await evaluate(current),ids[0]);
    await evaluate("window.fetch=window.originalFetch");
    await click('[data-complete-exercise]');
    await wait(current+"==="+JSON.stringify(ids[1]));
    assert.equal(await evaluate(primary+".textContent"),'Save Set');
    assert.equal(await evaluate("document.querySelectorAll('[data-progress-exercise][data-complete]').length"),1);
    await click('[data-complete-exercise]');
    await wait(primary+".textContent==='Complete Workout' && !"+secondary+".disabled");
    assert.equal(await evaluate(secondary+".textContent"),'Mark Exercise Incomplete');
    await shot('sticky-workout-complete');
    await visit('/?session_id='+sessionId,'[data-save-button]');
    await wait(primary+".textContent==='Complete Workout'");
    await click('[data-complete-exercise]');
    await wait(primary+".textContent==='Save Set' && !"+secondary+".disabled");
    assert.equal(await evaluate(secondary+".textContent"),'Complete Exercise');
    assert.equal(await evaluate("document.querySelectorAll('[data-progress-exercise][data-complete]').length"),1);
    await visit('/?session_id='+sessionId,'[data-save-button]');
    await wait(primary+".textContent==='Save Set'");
    await click('[data-complete-exercise]');
    await wait(primary+".textContent==='Complete Workout' && !"+primary+".disabled");
    await click('[data-save-button]');
    await wait("location.pathname==='/history'");
    console.log('Workout controls: 75/25 sizing at three phone widths, draft guard, save, server-error recovery, fixed and extra completion, reload, reopen, and finish passed.');
  } finally { if(ws)ws.close(); chrome.kill(); }
})().catch(error=>{console.error(error);process.exitCode=1;});
