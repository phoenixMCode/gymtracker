// Run against a disposable local preview with DISPOSABLE_PREVIEW=1.
const {spawn} = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
if (process.env.DISPOSABLE_PREVIEW !== '1') throw Error('Disposable preview required');
const origin = process.env.PREVIEW_URL || 'http://127.0.0.1:18765';
if (!['localhost','127.0.0.1'].includes(new URL(origin).hostname)) throw Error('Local preview required');
const chrome = spawn(process.env.CHROME_PATH || 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe', [
  '--headless=new','--disable-gpu','--disable-background-networking','--no-first-run',
  '--remote-debugging-port=18766','--user-data-dir='+path.resolve('work/mobile-chrome-profile-' + process.pid),'about:blank'
], {stdio:'ignore'});
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
(async () => {
  let ws;
  try {
    let target;
    for (let i=0;i<80;i++) {
      try { target = (await (await fetch('http://127.0.0.1:18766/json/list')).json()).find(t=>t.type==='page'); if(target) break; } catch {}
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
    await visit('/calendar','#split-overview');
    assert.equal(await evaluate("!!document.querySelector('#split-overview a[href=\"/program/splits\"]')"),true,'View all splits');
    const assertProgram = async (width, height) => {
      const metrics = await evaluate(`(() => {
        const rail = document.querySelector('#calendar-week'), cards = [...rail.querySelectorAll('.calendar-day')];
        const viewport = rail.getBoundingClientRect(), second = cards[1].getBoundingClientRect();
        const split = document.querySelector('#split-overview').getBoundingClientRect();
        const nav = document.querySelector('.tabs').getBoundingClientRect();
        return { second: second.right, rail: viewport.right, screen: innerWidth, splitRight: split.right, split: split.bottom, nav: nav.top,
          actions: [...document.querySelectorAll('.split-card-actions a, .program-library-link')].map(a => a.getBoundingClientRect().height) };
      })()`);
      assert.ok(metrics.second <= metrics.rail + 1 && metrics.second <= metrics.splitRight + 1 && metrics.rail <= metrics.screen, 'Two complete calendar cards: '+JSON.stringify(metrics));
      assert.ok(metrics.split <= metrics.nav, 'Split summary fits above nav: '+JSON.stringify(metrics));
      assert.ok(metrics.actions.every(h=>h>=44), 'Touch targets: '+JSON.stringify(metrics));
      await shot('program-layout-'+width+'x'+height);
    };
    await assertProgram(390,844);
    await send('Emulation.setDeviceMetricsOverride',{width:375,height:667,deviceScaleFactor:1,mobile:true});
    await assertProgram(375,667);
    await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
    await visit('/program/splits/overview','.current-cycle');
    assert.equal(await evaluate("getComputedStyle(document.querySelector('.cycle-slot summary')).display"), 'grid','Accessible disclosure layout');
    await shot('split-layout-390');
    await evaluate("document.querySelector('.cycle-slot details').open=true");
    assert.equal(await evaluate("document.querySelector('.cycle-slot details').open"),true);
    await visit('/workout','#cardio-tracker');
    const bounds=await evaluate("({top:document.querySelector('#cardio-tracker').getBoundingClientRect().top, heading:document.querySelector('#cardio-heading').getBoundingClientRect().bottom})");
    assert.ok(bounds.heading < 680,'Cardio overview should fit above mobile navigation: '+JSON.stringify(bounds));
    await shot('workout-layout-390');
    console.log('390x844 program, split overview and workout layout passed',bounds);
  } finally { if(ws)ws.close(); chrome.kill(); }
})().catch(error=>{console.error(error);process.exitCode=1;});

