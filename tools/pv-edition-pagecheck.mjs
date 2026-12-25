#!/usr/bin/env node
// Public product routes must be full documents, not dialogs over the catalogue.
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {readFile} from 'node:fs/promises';
import {chromium} from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';

const port=19893,base=`http://127.0.0.1:${port}`;
const server=spawn('python3',['-m','http.server',String(port),'--bind','127.0.0.1'],{stdio:'ignore'});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
for(let i=0;i<70;i++){try{if((await fetch(base)).ok)break;}catch{}await sleep(120);}
const browser=await chromium.launch();
const errors=[];
try{
 for(const lang of ['en','zh-Hant','zh-Hans','ja','de','fr','ru']){
  const context=await browser.newContext({viewport:{width:390,height:844},locale:lang});
  const page=await context.newPage();page.on('pageerror',e=>errors.push(lang+': '+e.message));
  await page.goto(`${base}/poetry-voucher/shop.html?lang=${lang}`);
  await page.waitForFunction(()=>!!window.poetryShop);
  const choose=page.locator('.shop-line').first();
  assert.equal(await choose.evaluate(n=>n.tagName),'A','a line of the list is a real link (new tab, share)');
  assert.match(await choose.getAttribute('href'),/^edition\.html\?/);
  await choose.click();
  await page.waitForURL(/\/poetry-voucher\/edition\.html\?/);
  await page.locator('#voucher-hero-image').waitFor({state:'visible',timeout:30000});
  assert.equal(await page.locator('body').getAttribute('data-page'),'edition');
  assert.equal(await page.locator('main:visible').count(),1,'only one visible main landmark');
  assert.equal(await page.locator('#product-editor').evaluate(n=>n.tagName),'MAIN');
  assert.equal(await page.locator('#product-editor').evaluate(n=>n instanceof HTMLDialogElement),false);
  assert.equal(await page.locator('[data-price-list]').count(),0,'the product page does not carry the list');
  assert.equal(await page.locator('#pair-view').isHidden(),true,'single poem paper first');
  assert(await page.locator('#voucher-hero-image').evaluate(img=>img.naturalWidth>0));
  assert.equal(await page.locator('#original-script').inputValue(),lang==='zh-Hans'?'zh-Hans':'zh-Hant');
  assert.equal(await page.locator('#translation-options input:checked').count(),0,`${lang}: no paid translation is preselected`);
  assert.equal(await page.locator('#original-script-pick input,#font-pick input').count(),4,`${lang}: script and typeface are chosen in the open`);
  assert((await page.locator('#size-pick input').count())>=2);
  // Option names never break inside a word, and every choice can be pressed.
  const options=await page.evaluate(()=>[...document.querySelectorAll('.it-add .it-pick label,.view-switch button,#save-line')].filter(n=>n.checkVisibility()).map(n=>{const r=n.getBoundingClientRect(),text=n.textContent.trim(),upright=getComputedStyle(n).writingMode!=='horizontal-tb',words=document.createRange();words.selectNodeContents(n.querySelector('span')||n);const lines=new Set([...words.getClientRects()].filter(q=>q.width&&q.height).map(q=>Math.round(upright?q.left:q.top))).size;return {text,small:Math.min(r.width,r.height)<24,broken:lines>Math.max(1,text.split(/\s+/).length)};}));
  assert.deepEqual(options.filter(o=>o.small||o.broken).map(o=>o.text),[],`${lang}: options are at least 24 px and wrap only between words`);
  assert.equal(await page.locator('[data-shop="fictionalPrice"]').count(),0,`${lang}: no extra fiction label on the product page`);
  // Phone: the first choice is reachable within about a screen of arriving.
  const firstChoice=await page.locator('#original-script-pick').evaluate(n=>n.getBoundingClientRect().top+scrollY);
  assert(firstChoice<=844+200,`${lang}: first choice within ~1 screen on a phone (${Math.round(firstChoice)})`);
  assert(await page.locator('#edition-product-title').innerText());
  assert(await page.locator('#editor-price').innerText());
  // On a laptop the whole transaction is on the first screen: name, sum, price, the way into the bag, and the paper.
  await page.setViewportSize({width:1440,height:900});await page.evaluate(()=>scrollTo(0,0));
  const first=await page.evaluate(()=>{const at=q=>document.querySelector(q).getBoundingClientRect(),paper=at('#voucher-view');return {below:['#edition-name','#edition-sum','#editor-price','#save-line'].filter(q=>at(q).bottom>innerHeight||at(q).top<0),paper:Math.min(paper.bottom,innerHeight)-Math.max(paper.top,0)};});
  assert.deepEqual(first.below,[],`${lang}: on the first screen`);assert(first.paper>=500,`${lang}: the paper is on the first screen (${Math.round(first.paper)}px)`);
  // The proof runs its natural length: the wheel over it scrolls the page, not a box inside it.
  const desk=await page.locator('#voucher-view').boundingBox();
  await page.mouse.move(desk.x+desk.width/2,Math.min(desk.y+desk.height/2,700));await page.mouse.wheel(0,400);
  await page.waitForFunction(()=>scrollY>0,{},{timeout:3000}).catch(()=>{});
  assert(await page.evaluate(()=>scrollY>0),`${lang}: wheel over the proof scrolls the page`);
  await page.setViewportSize({width:390,height:844});await page.evaluate(()=>scrollTo(0,0));
  assert(await page.evaluate(()=>!!(document.querySelector('.controls').compareDocumentPosition(document.querySelector('.proof-area'))&Node.DOCUMENT_POSITION_FOLLOWING)),'the choices precede the proof in the DOM, as they do on the page');
  assert.equal(await page.evaluate(()=>[...document.querySelectorAll('#product-editor legend,#product-editor h2,#product-editor .eyebrow')].filter(n=>n.checkVisibility()&&/\b\d{2}\b/.test(n.textContent)).length),0,`${lang}: no step numbers on the product page`);
  assert((await page.locator('.view-switch button').evaluateAll(bs=>new Set(bs.map(b=>Math.round(b.getBoundingClientRect().top))).size))<=2,`${lang}: view buttons in one row or two`);
  assert((await page.title()).includes(await page.locator('#edition-name').textContent()),`${lang}: document title names the work`);
  for(const href of await page.locator('#ui-locale a').evaluateAll(as=>as.map(a=>a.getAttribute('href'))))assert.match(href,/[?&]work=/,`${lang}: language links keep the work`);
  for(const width of [320,390,768,1440]){
   await page.setViewportSize({width,height:844});
   assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),`${lang} ${width}: no horizontal overflow`);
   assert.notEqual(await page.evaluate(()=>getComputedStyle(document.body).overflow),'hidden',`${lang} ${width}: body must scroll`);
  }
  // Everything is reached by keyboard, and what has the focus is in view.
  await page.setViewportSize({width:1440,height:900});await page.evaluate(()=>{scrollTo(0,0);document.activeElement?.blur();});
  const reached=new Set();
  for(let i=0;i<60&&!reached.has('save-line');i++){await page.keyboard.press('Tab');const at=await page.evaluate(()=>{const n=document.activeElement,shown=n.matches('.it-pick input')?n.closest('label'):n,r=shown.getBoundingClientRect();return {in:n.closest('[id$="-pick"],#translation-options,#save-line')?.id,seen:r.top>=0&&r.bottom<=innerHeight+1,name:n.id||n.value};});if(at.in){reached.add(at.in);assert(at.seen,`${lang}: ${at.name} has the focus and is in view`);}}
  assert.deepEqual([...reached],['original-script-pick','font-pick','translation-options','size-pick','save-line'],`${lang}: choices reached by keyboard in the order they are read`);
  await page.setViewportSize({width:390,height:844});
  await page.locator('#translation-options').scrollIntoViewIfNeeded();
  assert(await page.evaluate(()=>scrollY>0),`${lang}: controls require normal page scroll`);
  const result=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice']).analyze();
  assert.deepEqual(result.violations.map(v=>({id:v.id,target:v.nodes.map(n=>n.target)})),[],lang+' product axe');
  await page.locator('#save-line').click();
  await page.locator('#bag-dialog').waitFor({state:'visible',timeout:30000});
  assert.equal(new URL(page.url()).pathname,'/poetry-voucher/edition.html','adding opens the bag on the product page');
  await page.locator('.bag-thumb').waitFor({state:'visible',timeout:30000});
  assert(await page.locator('.bag-thumb').evaluate(img=>img.naturalWidth===384),'bag shows the rendered voucher');
  assert.equal(await page.locator('.bag-line dl.line-specs dt').count(),2,'bag lists original and type');
  assert.equal(await page.locator('#bag-count').textContent(),'1');
  await page.locator('.bag-line').getByRole('button',{name:/Edit|編輯|编辑|編集|Bearbeiten|Modifier|Изменить/}).click();
  await page.waitForURL(/\/poetry-voucher\/edition\.html\?/);
  assert.equal(await page.locator('main:visible').count(),1);
  assert.equal(await page.locator('#save-line').innerText(),({en:'Save changes','zh-Hant':'儲存更改','zh-Hans':'保存更改',ja:'変更を保存',de:'Änderungen speichern',fr:'Enregistrer',ru:'Сохранить'})[lang]??await page.locator('#save-line').innerText());
  const restoredCopy=await page.evaluate(()=>SHOP_COPY.restored);
  assert(!restoredCopy.includes(await page.locator('#shop-status').textContent()),'no restore toast when moving between pages in one tab');
  await page.reload();await page.locator('#voucher-hero-image').waitFor({state:'visible',timeout:30000});
  assert.equal(await page.locator('#save-line').innerText(),await page.evaluate(()=>SHOP_COPY.save[SHOP_LANGS.indexOf(uiLocale)]),'reload keeps edit mode');
  await page.locator('#open-bag').click();await page.locator('#bag-dialog .dialog-close').click();
  assert.equal(new URL(page.url()).pathname,'/poetry-voucher/edition.html','closing the bag keeps the product page');
  await page.locator('#font').selectOption('site');
  await page.locator('#save-line').click();
  await page.locator('#bag-dialog').waitFor({state:'visible',timeout:30000});
  assert.equal(new URL(page.url()).searchParams.has('edit'),false,'saved edit leaves edit mode');
  assert.equal(await page.locator('.bag-line').count(),1,'editing must not duplicate a selection');
  const saved=await page.evaluate(()=>poetryShop.snapshot().bag);
  assert.equal(saved[0].font,'site');
  assert.equal(saved[0].quantity,1);
  console.log(`${lang}: independent route, responsive paper, localised defaults, axe, persistent bag/edit OK`);
  await context.close();
 }
 const context=await browser.newContext({viewport:{width:390,height:844}}),page=await context.newPage();
 for(const [w,h] of [[1440,900],[1024,768]]){
  await page.setViewportSize({width:w,height:h});await page.goto(base+'/poetry-voucher/edition.html?lang=en&work=jia-yi-a9-text');await page.locator('#voucher-hero-image').waitFor({state:'visible'});
  // Printer dots are shown 1:1 or smoothly scaled, never nearest-neighbour at a fraction.
  for(const width of [820,900,1024]){await page.setViewportSize({width,height:h});const r=await page.locator('#voucher-hero-image').evaluate(i=>({w:Math.round(i.getBoundingClientRect().width),mode:getComputedStyle(i).imageRendering}));assert(r.mode!=='pixelated'||r.w===384,`${width}: ${r.w}px ${r.mode}`);}
  assert.deepEqual(await page.evaluate(()=>[...document.querySelectorAll('body *')].filter(n=>n.checkVisibility()&&n.childNodes.length&&[...n.childNodes].some(c=>c.nodeType===3&&c.textContent.trim())&&/^EB/.test(getComputedStyle(n).fontFamily)&&Number(getComputedStyle(n).fontWeight)>=600).map(n=>n.tagName+'.'+n.className)),[],'no synthetic bold in EB Garamond');
 }
 await page.setViewportSize({width:390,height:844});
 // The configured edition lives in the URL: shareable, reloadable, validated.
 await page.goto(base+'/poetry-voucher/edition.html?lang=en&work=jia-yi-b3-text&tr=ja,xx&type=site&size=26');
 await page.locator('#voucher-hero-image').waitFor({state:'visible'});
 assert.deepEqual(await page.evaluate(()=>[[...document.querySelectorAll('#translation-options input:checked')].map(i=>i.value),font.value,size.value]),[['ja'],'site','26'],'edition restored from URL');
 await page.locator('#font-pick input[value="bitmap"]').check({force:true});
 let shared=new URL(page.url()).searchParams;
 assert.equal(await page.locator('#font').inputValue(),'bitmap');assert.equal(shared.get('type'),null);assert.equal(shared.get('size'),null);assert.equal(shared.get('tr'),'ja');
 await page.locator('#translation-options input[value="ja"]').uncheck({force:true});
 assert.equal(new URL(page.url()).searchParams.get('tr'),null,'default edition has a clean URL');
 await page.goto(base+'/poetry-voucher/shop.html?lang=en&work=jia-yi-b3-text');
 await page.waitForURL(/\/poetry-voucher\/edition\.html\?/);
 assert.equal(new URL(page.url()).searchParams.get('work'),'jia-yi-b3-text','old product URLs redirect');
 await page.goto(base+'/poetry-voucher/edition.html?lang=en&work=jia-yi-b3-text');
 await page.locator('#voucher-hero-image').waitFor({state:'visible'});
 // After adding, Continue browsing returns to the line that was chosen.
 await page.locator('#save-line').click();await page.locator('#bag-dialog').waitFor({state:'visible'});
 await page.locator('#bag-dialog [data-shop="continue"]').click();
 await page.waitForURL(/\/poetry-voucher\/shop\.html\?.*#work-choose-jia-yi-b3-text$/);
 await page.waitForFunction(()=>document.activeElement?.id==='work-choose-jia-yi-b3-text',{},{timeout:30000});
 assert(await page.evaluate(()=>{const r=document.activeElement.getBoundingClientRect();return r.top>=0&&r.bottom<=innerHeight;}),'continue browsing restores the chosen line into view');
 assert.equal(await page.locator('#bag-dialog').isVisible(),false);
 await page.goto(base+'/poetry-voucher/edition.html?lang=en&work=jia-yi-b3-text');
 await page.locator('#voucher-hero-image').waitFor({state:'visible'});
 // Leaving a product returns to the list, focused on the line that was chosen.
 await page.locator('#edition-back').click();
 await page.waitForURL(/\/poetry-voucher\/shop\.html\?.*#work-choose-jia-yi-b3-text$/);
 await page.waitForFunction(()=>document.activeElement?.id==='work-choose-jia-yi-b3-text',{},{timeout:30000});
 assert(await page.evaluate(()=>{const r=document.activeElement.getBoundingClientRect();return r.top>=0&&r.bottom<=innerHeight;}),'back link restores the chosen line into view');
 await page.goBack();await page.locator('#voucher-hero-image').waitFor({state:'visible'});
 const initial=(await page.locator('#edition-product-title').innerText());
 await page.locator('[data-locale="fr"]').click();
 assert.equal(new URL(page.url()).searchParams.get('work'),'jia-yi-b3-text');
 assert.notEqual(await page.locator('#edition-product-title').innerText(),initial,'localised title switches without losing work');
 await page.locator('#save-line').click();
 await page.locator('#bag-dialog').waitFor({state:'visible'});
 await page.locator('#to-checkout').click();await page.locator('#place-order').click();
 await page.waitForURL(/\/poetry-voucher\/order\.html\?/,{timeout:40000});
 await page.waitForFunction(()=>window.poetryShop?.snapshot().orders.length===1);
 assert.equal(await page.locator('.order-lines li').count(),1,'order summary lists the edition');
 const download=page.waitForEvent('download');await page.locator('.order-record [data-shop="orderPdf"]').click();
 assert((await readFile(await(await download).path())).toString('latin1').startsWith('%PDF-1.4'));
 console.log('Deep link, in-place locale selection, issued frozen PDF OK');
 await context.close();
 // A separate product document must preserve the bag when persistent storage
 // is unavailable. If all browser storage is disabled it must refuse navigation,
 // not silently lose a selected poem.
 for(const mode of ['local','both']){
  const blocked=await browser.newContext({viewport:{width:390,height:844}});
  await blocked.addInitScript(mode=>{
   const originalGet=Storage.prototype.getItem,originalSet=Storage.prototype.setItem;
   const deny=store=>store===window.localStorage||(mode==='both'&&store===window.sessionStorage);
   Storage.prototype.getItem=function(...args){if(deny(this))throw new DOMException('Storage restricted','SecurityError');return originalGet.apply(this,args);};
   Storage.prototype.setItem=function(...args){if(deny(this))throw new DOMException('Storage restricted','SecurityError');return originalSet.apply(this,args);};
  },mode);
  const restricted=await blocked.newPage();
  restricted.on('pageerror',e=>errors.push('blocked-'+mode+': '+e.message));
  await restricted.goto(base+'/poetry-voucher/edition.html?lang=en&work=jia-yi-a1-text');
  await restricted.locator('#voucher-hero-image').waitFor({state:'visible'});
  await restricted.locator('#save-line').click();
  if(mode==='local'){
   assert.equal(new URL(restricted.url()).pathname,'/poetry-voucher/edition.html');
   await restricted.waitForFunction(()=>window.poetryShop?.snapshot().bag.length===1,{},{timeout:30000}).catch(()=>{});
   assert.equal((await restricted.evaluate(()=>poetryShop.snapshot())).bag.length,1,'session storage keeps bag');
   await restricted.locator('#bag-dialog').waitFor({state:'visible',timeout:30000});
   assert((await restricted.locator('#storage-note').innerText()).includes('tab'),'storage limitation disclosed');
  }else{
   assert.equal(new URL(restricted.url()).pathname,'/poetry-voucher/edition.html','refuse irreversible navigation without either storage');
   assert.equal((await restricted.evaluate(()=>poetryShop.snapshot())).bag.length,0,'no phantom order');
   assert((await restricted.locator('#shop-status').innerText()).includes('disabled'),'visible storage warning');
  }
  await blocked.close();
 }
 console.log('Blocked-localStorage and blocked-all-storage regression paths OK');
 assert.deepEqual(errors,[],'JavaScript errors');
}finally{await browser.close();server.kill();}
