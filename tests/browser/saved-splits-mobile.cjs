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
    await send('Page.navigate',{url:origin+'/program'});
    await wait("document.readyState==='complete' && !!document.querySelector('#library-search')");
    await evaluate("const q=document.querySelector('#library-search'); q.value='BENCH press'; q.dispatchEvent(new Event('input',{bubbles:true}))");
    const library=await evaluate("Array.from(document.querySelectorAll('.exercise-entry:not([hidden])')).map(e=>e.dataset.name)");
    assert.ok(library.some(name=>name.toLowerCase().includes('bench press')), 'Program library search');
    assert.ok(library.length < await evaluate("document.querySelectorAll('.exercise-entry').length"), 'Program results filtered');
    await send('Page.navigate',{url:origin+'/program/splits'});
    await wait("document.readyState==='complete' && !!document.querySelector('form[action$=create]')");
    assert.equal(await evaluate('document.documentElement.scrollWidth <= innerWidth'),true,'Library horizontal overflow');
    await evaluate("document.querySelector('form[action$=create] input[name=name]').value='Mobile test split'; document.querySelector('form[action$=create]').requestSubmit()");
    await wait("location.search.includes('edit=') && !!document.querySelector('[data-saved-editor] input[data-never], [data-saved-slots] .saved-slot')");
    await evaluate("document.querySelector('[data-saved-slots] .saved-slot > details').open=true; const q=document.querySelector('[aria-label=\"Find an exercise or muscle\"]'); q.value='BENCH press'; q.dispatchEvent(new Event('input', {bubbles:true}))");
    const found=await evaluate("Array.from(document.querySelector('[aria-label=\"Choose exercise\"]').options).map(o=>o.textContent)");
    assert.ok(found.some(name=>name.toLowerCase().includes('bench press')), 'Search finds matching exercise');
    assert.ok(found.every(name=>name==='Choose exercise' || name.toLowerCase().includes('bench press')), 'Search excludes unrelated exercises');
    await evaluate("Array.from(document.querySelectorAll('[data-saved-slots] button')).find(b=>b.textContent==='Add exercise').click()");
    assert.equal(await evaluate("JSON.parse(document.querySelector('[data-saved-value]').value)[0].items.length"),1);
    await evaluate("Array.from(document.querySelectorAll('[data-saved-slots] button')).find(b=>b.textContent==='Remove').click(); document.querySelector('[data-saved-slots] .saved-slot > details').open=false");
    await evaluate("document.querySelector('[data-add-rest]').click(); document.querySelector('[data-add-workout]').click()");
    assert.equal(await evaluate("document.querySelectorAll('[data-slot-index]').length"),3);
    assert.equal(await evaluate('document.documentElement.scrollWidth <= innerWidth'),true,'Editor horizontal overflow');
    const box=await evaluate(`(() => {const a=document.querySelectorAll('[data-saved-grip]');a[0].scrollIntoView({block:'start'});window.scrollBy(0,-100);const x=a[0].getBoundingClientRect(),y=a[1].getBoundingClientRect();return {x:x.x+x.width/2,y:x.y+x.height/2,ty:y.y+y.height/2};})()`);
    await send('Input.dispatchMouseEvent',{type:'mousePressed',x:box.x,y:box.y,button:'left',clickCount:1});
    for(let i=1;i<=8;i++) await send('Input.dispatchMouseEvent',{type:'mouseMoved',x:box.x,y:box.y+(box.ty-box.y)*i/8,button:'left',buttons:1});
    await send('Input.dispatchMouseEvent',{type:'mouseReleased',x:box.x,y:box.ty,button:'left',clickCount:1});
    assert.equal(await evaluate("JSON.parse(document.querySelector('[data-saved-value]').value)[0].rest"),true,'Vertical drag reorder');
    const touch=await evaluate(`(() => {const a=document.querySelectorAll('[data-saved-grip]');a[0].scrollIntoView({block:'start'});window.scrollBy(0,-100);const x=a[0].getBoundingClientRect(),y=a[1].getBoundingClientRect();return {x:x.x+x.width/2,y:x.y+x.height/2,ty:y.y+y.height/2};})()`);
    await send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:touch.x,y:touch.y}]});
    for(let i=1;i<=8;i++) await send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[{x:touch.x,y:touch.y+(touch.ty-touch.y)*i/8}]});
    await send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});
    assert.equal(await evaluate("!!JSON.parse(document.querySelector('[data-saved-value]').value)[0].rest"),false,'Touch reorder');
    fs.mkdirSync('work',{recursive:true});
    const shot=await send('Page.captureScreenshot',{format:'png'});
    fs.writeFileSync(path.resolve('work/saved-splits-390x844.png'),Buffer.from(shot.data,'base64'));
    await evaluate("window.__beforeSave=true; document.querySelector('[data-saved-editor]').requestSubmit()");
    await wait("!window.__beforeSave && document.readyState==='complete' && !!document.querySelector('[data-saved-editor]') && document.querySelector('[data-saved-value]').value.includes('rest')");
    assert.equal(await evaluate('document.documentElement.scrollWidth <= innerWidth'),true);
    const libraryUrl = await evaluate("document.querySelector('a[href*=library]').href");
    assert.equal(libraryUrl, origin+'/program#library');
    await send('Page.navigate', {url: libraryUrl});
    await wait("document.querySelector('#library')?.open");
    await evaluate(`
      document.querySelector('#library > details > summary').click();
      document.querySelector('#exercise_name').value = 'Mobile curl';
      document.querySelector('#library .muscle-picker summary').click();
    `);
    const tap = async selector => {
      const point = await evaluate(`(() => {
        const input = document.querySelector('${selector}');
        input.scrollIntoView({block:'center',behavior:'instant'});
        const box = input.getBoundingClientRect();
        return {x:box.x+box.width/2,y:box.y+box.height/2};
      })()`);
      await send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[point]});
      await send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});
      await pause(200);
    };
    await tap('#library input[value="Biceps"]');
    await tap('#library input[value="Forearms"]');
    assert.equal(await evaluate("document.querySelectorAll('#library > details form input:checked').length"),2);
    assert.ok(await evaluate('document.documentElement.scrollWidth <= innerWidth'));
    await tap('#library > details button[type=submit]');
    const entry = '.exercise-entry[data-name="Mobile curl"]';
    await wait(`!!document.querySelector('${entry}')`);
    await evaluate(`document.querySelector('#library').open=true; document.querySelector('${entry}').open=true;
      document.querySelector('${entry} .muscle-picker summary').click()`);
    await tap(entry+' input[value="Forearms"]');
    await tap(entry+' .muscle-picker:nth-of-type(2) summary');
    await tap(entry+' input[name=supporting_muscles][value="Lats"]');
    assert.ok(await evaluate('document.documentElement.scrollWidth <= innerWidth'));
    await tap(entry+' button[type=submit]');
    await wait(`location.hash.startsWith('#library-') && document.querySelector('${entry}').textContent.includes('Supporting: Lats')`);
    assert.equal(await evaluate(`document.querySelector('${entry}').dataset.muscles`),'Biceps,Lats');
    console.log('Mobile exercise create and edit passed');
    console.log('390x844 mobile library, editor, vertical drag and save passed');
  } finally { if(ws)ws.close(); chrome.kill(); }
})().catch(error=>{console.error(error);process.exitCode=1;});
