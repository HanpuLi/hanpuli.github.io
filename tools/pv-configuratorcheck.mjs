#!/usr/bin/env node
// The price list and the sum: every poem in the shop stands on one page with what the till counts in it and what
// that comes to; its own page adds the same sum up in the open; an option changes the price by what it says.
import assert from 'node:assert/strict';
import {chromium,webkit} from '@playwright/test';
import {spawn} from 'node:child_process';
import {readFile} from 'node:fs/promises';
const base='http://127.0.0.1:19864';
const works=JSON.parse(await readFile(new URL('../poetry-voucher/editions.json',import.meta.url),'utf8')).works;
const LANGS=['en','zh-Hant','zh-Hans','ja','de','fr','ru'];
const server=spawn('python3',['-u','-m','http.server','19864','--bind','127.0.0.1'],{stdio:['ignore','pipe','ignore']});
// Only this server's own word that it is up will do: one left on the port by an earlier run would answer for another folder.
await new Promise((up,down)=>{server.stdout.once('data',up);server.once('exit',()=>down(new Error('port 19864 is held by another server')));});
const browser=await chromium.launch();

// How each edition writes a number and a sum of money, worked out here and not taken from the page.
const DIGITS='〇一二三四五六七八九';
const han=n=>n<10?DIGITS[n]:n<100?(n<20?'':DIGITS[Math.floor(n/10)])+'十'+(n%10?DIGITS[n%10]:''):DIGITS[Math.floor(n/100)]+'百'+(n%100===0?'':n%100<10?'零'+DIGITS[n%100]:(n%100<20?'一':'')+han(n%100));
assert.deepEqual([8,10,16,50,100,139,160,212,225,380,410,105].map(han),['八','十','十六','五十','一百','一百三十九','一百六十','二百一十二','二百二十五','三百八十','四百一十','一百零五']);
const figure=(lang,n)=>lang.startsWith('zh')?han(n):String(n);
const money=(lang,pence)=>{
 if(lang.startsWith('zh'))return pence<100?han(pence)+'便士':han(Math.floor(pence/100))+(lang==='zh-Hans'?'镑':'鎊')+DIGITS[Math.floor(pence%100/10)]+DIGITS[pence%10];
 const amount=(pence/100).toFixed(2);
 return ['de','fr','ru'].includes(lang)?amount.replace('.',',')+' £':'£'+amount;
};
const WORK={'zh-Hant':'詩券','zh-Hans':'诗券',ja:'詩券'},home=lang=>({en:'/','zh-Hant':'/zh/','zh-Hans':'/zh-hans/'}[lang]||`/${lang}/`);
const plain=text=>text.replace(/[\u00a0\u202f]/g,' ').trim();

const open=async(page,path,ready)=>{
 // A resource the local server dropped is asked for again; anything else that goes wrong is a failure.
 for(let attempt=0;;attempt++){
  const failures=[],note=request=>failures.push(request.url()+' '+request.failure()?.errorText);
  page.on('requestfailed',note);
  try{await page.goto(base+'/poetry-voucher/'+path);await page.waitForFunction(ready,null,{timeout:30000});return;}
  catch(error){if(attempt===2||!failures.some(value=>value.startsWith(base+'/')))throw error;console.warn('retry after '+failures.slice(0,2).join('; '));}
  finally{page.off('requestfailed',note);}
 }
};
// What a page was showing when the step after it did not come: where it is, which box keeps the bag's button off it and
// how, what is still in transition, what it says to the reader, and what the network and the scripts had to say.
const told=page=>{
 const waiting=new Set(),said=[];
 page.on('request',r=>waiting.add(r.url()));page.on('requestfinished',r=>waiting.delete(r.url()));
 page.on('requestfailed',r=>{waiting.delete(r.url());said.push('failed '+r.url()+' '+r.failure()?.errorText);});page.on('pageerror',e=>said.push(e.message));
 return async()=>{
  const seen=await page.evaluate(()=>{
   const text=id=>document.getElementById(id)?.textContent||'',hero=document.getElementById('voucher-hero-image'),boxes=[];
   for(let n=document.getElementById('save-line');n;n=n.parentElement){
    const s=getComputedStyle(n),r=n.getBoundingClientRect();
    boxes.push(`${n.localName}${n.id&&'#'+n.id}${[...n.classList].map(name=>'.'+name).join('')} ${[r.width,r.height].map(Math.round).join('×')} at ${[r.left,r.top].map(Math.round)}, ${s.display}, ${s.position}, ${s.visibility}${n.checkVisibility({visibilityProperty:true,opacityProperty:true,contentVisibilityAuto:true})?'':', NOT ON SHOW'}`);
   }
   return {at:location.href,set:JSON.stringify(document.documentElement.dataset),proof:hero&&!hero.hidden&&hero.naturalWidth,says:[text('editor-status'),text('preview-status'),text('shop-status')].filter(Boolean),
    moving:document.getAnimations().slice(0,4).map(a=>`${a.transitionProperty||a.animationName} ${a.playState} ${a.currentTime}`),boxes};
  }).catch(error=>({page:error.message.split('\n')[0]}));
  // The faces its words are in, which only Chromium tells.
  seen.faces=await (async()=>{
   const cdp=await page.context().newCDPSession(page);await cdp.send('DOM.enable');await cdp.send('CSS.enable');
   const {root}=await cdp.send('DOM.getDocument'),{nodeId}=await cdp.send('DOM.querySelector',{nodeId:root.nodeId,selector:'#save-line'});
   return (await cdp.send('CSS.getPlatformFontsForNode',{nodeId})).fonts.map(face=>`${face.familyName} for ${face.glyphCount}`);
  })().catch(()=>'not known');
  return Object.entries({...seen,waiting:[...waiting].slice(0,8),said:said.slice(0,8)}).map(([key,value])=>`  ${key}: ${Array.isArray(value)?value.join('\n    '):value}`).join('\n');
 };
};
// Every kind of trouble once, with the number of places it is in, and not only the first few lines of the first kind.
const gathered=lines=>{
 const kinds=new Map();
 for(const line of lines){const kind=line.replace(/^.*? @ \d+[^:]*: /,'').replace(/"[^"]*"/g,'""').replace(/\d+/g,'0').split(': ')[0];kinds.set(kind,[...kinds.get(kind)||[],line]);}
 return [...kinds.values()].map(found=>`${found.length} × ${found[0]}`).join('\n');
};
const LIST=()=>!!window.poetryShop&&works.length>0&&document.documentElement.dataset.uiLocale;
const PRODUCT=()=>{const img=document.querySelector('#voucher-hero-image');return !!window.poetryShop&&img&&!img.hidden&&img.naturalWidth>0;};

try{
 // ── the list says what the till says ──
 for(const lang of LANGS){
  const page=await browser.newPage({viewport:{width:1440,height:900}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
  await open(page,'shop.html?lang='+lang,LIST);
  const rows=await page.evaluate(()=>[...document.querySelectorAll('.shop-line')].map(line=>{
   const counted=[...line.querySelectorAll('.rl-n')].map(cell=>[...cell.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent).join('').trim());
   const q=quotePoem(works.find(work=>work.id===line.dataset.work).poem,'','bitmap');
   return {id:line.dataset.work,name:line.querySelector('.rl-t').textContent,number:line.querySelector('.rl-no').textContent,counted,price:line.querySelector('.rl-p').textContent,asked:[q.characters,q.lines,q.stanzas,q.price],href:line.getAttribute('href')};
  }));
  assert.deepEqual(rows.map(row=>row.id),works.map(work=>work.id),lang+': every edition once, in the order of the library');
  for(const row of rows){
   assert.deepEqual([...row.counted,plain(row.price)],[...row.asked.slice(0,3).map(n=>figure(lang,n)),money(lang,row.asked[3])],`${lang} ${row.id}: the line has the till's counts and price`);
   assert.equal(row.href,`edition.html?lang=${lang}&work=${row.id}`);
  }
  assert.equal(new Set(rows.map(row=>row.number+'|'+row.name)).size,rows.length,lang+': no two lines read the same');
  // The rates stand level with the counts they multiply, in every row of the sheet.
  const level=await page.evaluate(()=>[...document.querySelectorAll('.rl-band,.rl-rows')].map(sheet=>{
   const key=sheet.querySelector('.rl-key'),line=sheet.querySelector('.shop-line'),upright=sheet.matches('.rl-band'),at=n=>{const r=n.getBoundingClientRect();return Math.round(upright?r.top:r.right);};
   return key?[...key.querySelectorAll('.rl-n,.rl-p')].map((cell,i)=>[cell.textContent.trim().length>0,Math.abs(at(cell)-at(line.querySelectorAll('.rl-n,.rl-p')[i]))<=1]):null;}));
  assert(level.length>=1&&level.every(cells=>cells?.length===4&&cells.every(([written,even])=>written&&even)),`${lang}: every row of the sheet has its rates, level with the counts: ${JSON.stringify(level)}`);
  assert((await page.locator('.rl-h').textContent()).includes({en:'fictional','zh-Hant':'模擬','zh-Hans':'模拟',ja:'架空',de:'fiktiv',fr:'fictif',ru:'вымышлен'}[lang]),lang+': the list says the checkout is fictional before anything is chosen');
  assert(await page.locator('[data-order-link]').isHidden(),lang+': no orders link before a voucher has been issued');
  // The six words and where they lead are those of the site's own pages in this language.
  const [here,site]=await page.evaluate(async about=>{
   const words=doc=>[...doc.querySelectorAll('.z-nav a')].map(a=>[a.getAttribute('href'),a.textContent.replace(/\s+/g,' ').trim()]);
   return [words(document),words(new DOMParser().parseFromString(await (await fetch(about)).text(),'text/html'))];
  },home(lang)+'about.html');
  assert.equal(here.length,6);assert.deepEqual(here,site,lang+': the navigation is the one the site has in this language');
  assert.deepEqual(errors,[],lang+' page errors');await page.close();
 }
 console.log(`${works.length} lines in seven languages agree with the till`);

 // ── in the bag a work goes by the name it has in the list, with the same small words beside it ──
 await Promise.all(LANGS.map(async lang=>{
  const context=await browser.newContext({viewport:{width:1280,height:900}}),page=await context.newPage();
  for(const part of [works.slice(0,24),works.slice(24)]){
   await open(page,'shop.html?lang='+lang,LIST);
   await page.evaluate(ids=>{
    const lines=ids.map(id=>{const work=works.find(one=>one.id===id);return {workId:id,title:work.title,author:work.author,poem:work.poem,locale:'zh-Hant',translations:[],font:'bitmap',size:TYPE_CONFIG.defaultSize,quantity:1};});
    sessionStorage.clear();localStorage.setItem('poetry-voucher-bag-v1',JSON.stringify({version:1,savedAt:Date.now(),lines}));
   },part.map(work=>work.id));
   await open(page,'shop.html?lang='+lang,LIST);
   const named=await page.evaluate(ids=>{
    const text=(n,s)=>n.querySelector(s)?.textContent.trim()||'',small=(...words)=>words.filter(Boolean).join('\u2003');
    return [ids.map(id=>document.querySelector(`[data-price-list] [data-work="${id}"]`)).map(a=>[text(a,'.rl-t b'),small(text(a,'.rl-no'),text(a,'.rl-t small'))]),[...document.querySelectorAll('.bag-line')].map(n=>[text(n,'h3'),text(n,'.bag-preface')])];
   },part.map(work=>work.id));
   assert.equal(named[0].length,part.length);assert.deepEqual(named[1],named[0],lang+': the bag and the list call a work by one name');
   await page.locator('#open-bag').click();await page.locator('#to-checkout').click();
   assert.deepEqual(await page.locator('.checkout-line > span').evaluateAll(all=>all.map(n=>[n.firstChild.data,n.querySelector('small:not(.micro)')?.textContent||''])),named[0],lang+': and so does the till');
  }
  await context.close();
 }));
 console.log(`${works.length} works keep their names in the bag and at the till, in seven languages`);

 // ── as a page opens, no column of words stands against the next one ──
 // WebKit lets an upright block keep the width it had before its words were there, until something lays it out anew. So
 // each page opens in the width it is looked at in, and no window and no option is changed before.
 // The works of a wide list have a little more between them, and rather start a new row than come closer. The signature
 // stands at the left end of the list, under the last column where it has a row of its own.
 const against=[],look=page=>page.evaluate(async()=>{
  await document.fonts.ready;await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
  const columns=[],texts=document.createTreeWalker(document.querySelector('[data-price-list],.it-line'),NodeFilter.SHOW_TEXT);
  while(texts.nextNode()){
   const text=texts.currentNode,host=text.parentElement,style=getComputedStyle(host);
   if(!text.data.trim()||!style.writingMode.startsWith('vertical')||!host.checkVisibility({visibilityProperty:true})||host.getBoundingClientRect().width<=1)continue;
   const words=document.createRange();words.selectNodeContents(text);
   for(const box of words.getClientRects())if(box.height>2)columns.push({host,middle:(box.left+box.right)/2,em:parseFloat(style.fontSize),top:box.top,bottom:box.bottom});
  }
  let least=[Infinity];
  for(const [i,a] of columns.entries())for(const b of columns.slice(i+1)){
   const apart=Math.abs(a.middle-b.middle);if(a.host===b.host||apart<2||Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)<4)continue;
   const gap=apart-(a.em+b.em)/2;if(gap<least[0])least=[gap,...[a,b].map(column=>column.host.textContent.trim().slice(0,10))];
  }
  const sign=document.querySelector('.rl-sign'),middle=node=>{const box=node.getBoundingClientRect();return (box.left+box.right)/2;};
  return {least,sign:sign&&middle(sign)-Math.min(...[...sign.parentElement.querySelectorAll('.rl-t b')].map(middle))};
 });
 for(const engine of [chromium,webkit]){
  const fresh=await engine.launch(),wanted=['zh-Hant','zh-Hans'].flatMap(lang=>['shop.html?',...works.map(work=>`edition.html?work=${work.id}&`)].map(path=>path+'lang='+lang));
  const visit=async(page,path,width,apart)=>{
   await open(page,path,()=>window.poetryShop&&works.length>0&&!document.querySelector('main .it-wait'));
   const {least:[gap,...words],sign}=await look(page),at=`${engine.name()} ${path} @ ${width}: `;
   if(!Number.isFinite(gap)||gap<apart)against.push(at+(Number.isFinite(gap)?`${gap.toFixed(1)} px between ${words.join(' and ')}`:'no columns'));
   if(path.startsWith('shop')&&!(sign<1))against.push(`${at}the signature is ${sign} px to the right of the last column`);
  };
  await Promise.all([...[320,390,430].flatMap(width=>[0,1].map(async half=>{
   const context=await fresh.newContext({viewport:{width,height:844}}),page=await context.newPage();
   for(const path of wanted.filter((_,i)=>i%2===half))await visit(page,path,width,8);
   await context.close();
  })),(async()=>{
   for(const width of [768,900,1000,1100,1280,1440]){
    const context=await fresh.newContext({viewport:{width,height:900}}),page=await context.newPage();
    for(const path of wanted.filter(path=>path.startsWith('shop')))await visit(page,path,width,10);
    await context.close();
   }
  })()]);
  await fresh.close();
 }
 assert.equal(against.length,0,`${against.length} places where one column stands against the next, or the signature out of its own\n${against.slice(0,10).join('\n')}`);
 console.log(`${works.length} works and the list open with every column clear of the next, on a phone and the list also in wider windows, in Chromium and WebKit`);

 // ── nothing leaves its place: list, product, bag, till and order, with the reading options on or off ──
 // In both engines; on narrow screens once more with 15 px kept for a scrollbar, as Windows and Linux do; and the upright
 // pages once more with every character as wide as a whole number of pixels, as Chrome on Linux sets them.
 const SCROLLBAR='beside a scrollbar',WHOLE='in whole pixels';
 const measured=[],WIDTHS=[320,390,440,480,640,900,1100,1280,1728],REST=['large','spacing','measure','simple','motion','contrast'];
 const READING=[[],['large','spacing'],['dyslexia',...REST],['sans',...REST]],other=await webkit.launch();
 // `must` is what the page is there for: a page that shows nothing has nothing out of place either.
 const measure=async(page,where,kind,must)=>{
  if(kind)await page.evaluate(kind=>{
   // Neither is added where the system does it already.
   const has=innerWidth-document.documentElement.getBoundingClientRect().width,sheet=new CSSStyleSheet(),word=document.createElement('span');
   word.textContent='文'.repeat(10);word.style.cssText='position:absolute;white-space:nowrap;font:15.6px var(--han)';document.body.append(word);const whole=word.getBoundingClientRect().width>158;word.remove();
   sheet.replaceSync(kind==='beside a scrollbar'?`html{padding-right:${Math.max(0,15-has)}px}`:whole?'':'*{letter-spacing:calc(round(nearest,1em,1px) - 1em)!important}');document.adoptedStyleSheets=[sheet];
  },kind);
  for(const options of kind===WHOLE?READING.filter(options=>!options.includes('spacing')):READING)for(const width of kind===SCROLLBAR?WIDTHS.slice(0,4):WIDTHS){
   await page.setViewportSize({width,height:900});
   // Chosen in the reading options of the page, as a reader does.
   if(width===WIDTHS[0])await page.evaluate(async options=>{
    for(const control of document.querySelectorAll('[data-reading-pref]'))if(control.checked!==options.includes(control.dataset.readingPref)){control.checked=!control.checked;control.dispatchEvent(new Event('change',{bubbles:true}));}
    const set=[...document.documentElement.attributes].filter(a=>a.name.startsWith('data-reading-')).map(a=>a.name.slice(13)).sort();
    if(set.join()!==[...options].sort().join())throw Error('reading options '+set+' for '+options);
    await document.fonts.ready;
   },options);
   await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))));
   const found=await page.evaluate(must=>{
    const root=document.documentElement,body=document.body,edge=body.getBoundingClientRect().right,open=document.querySelector('dialog[open]'),out=[];
    const wanted=document.querySelector(must),size=wanted?.getBoundingClientRect();
    if(!wanted?.checkVisibility({visibilityProperty:true,opacityProperty:true})||!size.width||!size.height)out.push(must+' is not on show');
    const over=Math.max(root.scrollWidth-Math.round(root.getBoundingClientRect().width),body.scrollWidth-body.clientWidth);if(over>0)out.push('page wider than the screen by '+over+' px');
    if(open&&open.scrollWidth>open.clientWidth+1)out.push('dialog wider than itself by '+(open.scrollWidth-open.clientWidth)+' px');
    // Every word on show, as tall as its letters and not as its line.
    const texts=document.createTreeWalker(open||document.body,NodeFilter.SHOW_TEXT),boxes=[];
    while(texts.nextNode()){
     const text=texts.currentNode,host=text.parentElement;
     if(!text.data.trim()||!host.checkVisibility({visibilityProperty:true,opacityProperty:true})||host.closest('option,script,style,template')||(!open&&host.closest('dialog')))continue;
     let cut=false;for(let n=host;n&&n!==document.body;n=n.parentElement)if(getComputedStyle(n).clipPath!=='none'||n.getBoundingClientRect().width<=1){cut=true;break;}
     if(cut)continue;
     const style=getComputedStyle(host),em=parseFloat(style.fontSize)*.9,upright=style.writingMode.startsWith('vertical');
     for(const [from,to] of host.closest('pre')?[...text.data.matchAll(/\S+/g)].map(m=>[m.index,m.index+m[0].length]):[[0,text.data.length]]){
      const words=document.createRange();words.setStart(text,from);words.setEnd(text,to);
      for(const r of words.getClientRects())if(r.width>1&&r.height>1){const x=(r.left+r.right)/2,y=(r.top+r.bottom)/2;boxes.push({node:text,site:!!host.closest('.z-top')&&!host.closest('.shop-doors'),text:text.data.slice(from,to).trim().slice(0,16),face:style.fontFamily,upright,left:upright?x-em/2:r.left,right:upright?x+em/2:r.right,top:upright?r.top:y-em/2,bottom:upright?r.bottom:y+em/2});}
     }
    }
    const off=boxes.find(box=>box.left<-1||box.right>edge+1);if(off)out.push('"'+off.text+'" is off the screen');
    // The words of the site's own header are measured against each other by layoutcheck.
    pairs:for(let i=0;i<boxes.length;i++)for(let k=i+1;k<boxes.length;k++){const a=boxes[i],b=boxes[k];if(a.node!==b.node&&!(a.site&&b.site)&&Math.min(a.right,b.right)-Math.max(a.left,b.left)>1.5&&Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>1.5){out.push('"'+a.text+'" and "'+b.text+'" lie over each other');break pairs;}}
    // The typeface a reader asks for holds for every word, in the columns as in the lines. Only where the system's
    // Chinese has no height when it is set upright do the columns keep the face of the site.
    const word=document.createElement('span');word.textContent='文';word.style.cssText='position:absolute;writing-mode:vertical-rl;font-family:system-ui,sans-serif';body.append(word);
    const flat=word.getBoundingClientRect().height<1,asked=root.matches('[data-reading-sans],[data-reading-dyslexia]');word.remove();
    if(root.hasAttribute('data-han-own')!==(asked&&flat&&root.dataset.uiLocale.startsWith('zh')))out.push('the columns '+(flat?'fall in on themselves':'keep the face of the site for no reason'));
    if(asked){
     const own=[...new Set(boxes.filter(box=>!(flat&&box.upright)&&!/^("?OpenDyslexic|system-ui)/.test(box.face)).map(box=>box.text))];
     if(own.length)out.push('not in the typeface the reader asked for: '+own.slice(0,5).join(', '));
    }
    // 雙行夾註: a short note keeps to two lines, a long one to three. A Chinese name is one column.
    for(const note of document.querySelectorAll('.rl-v .rl-t small')){const rows=Math.round(note.getBoundingClientRect().width/parseFloat(getComputedStyle(note).lineHeight));if(rows>3||(note.textContent.length<=30&&rows>2))out.push('note set in '+rows+' lines: '+note.textContent);
     const words=document.createRange();words.selectNodeContents(note);const tops=[...words.getClientRects()].map(r=>r.top);if(Math.max(...tops)-Math.min(...tops)>2)out.push('the lines of a note do not begin level: '+note.textContent);}
    for(const name of document.querySelectorAll('.rl-v .rl-t b,html[data-ui-locale^="zh"] #edition-name'))if(name.getBoundingClientRect().width>parseFloat(getComputedStyle(name).fontSize)*1.9)out.push('name broken in two: '+name.textContent);
    return out;
   },must);
   for(const text of found)measured.push(`${where} @ ${width}${options.length?' with '+options.join(' '):''}: ${text}`);
  }
  // Back to a desk, and still before anything is pressed.
  await page.setViewportSize({width:1280,height:900});await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))));
 };
 for(const [engine,kind,langs] of [[browser,'',LANGS],[other,'',LANGS],[browser,SCROLLBAR,LANGS],[browser,WHOLE,LANGS.filter(lang=>lang.startsWith('zh'))]])await Promise.all(langs.map(async lang=>{
  const page=await (await engine.newContext({viewport:{width:1280,height:900},reducedMotion:'reduce'})).newPage(),at=name=>`${engine.browserType().name()}${kind&&' '+kind} ${lang} ${name}`;
  const tell=told(page);let where=at('list');
  try{
   await open(page,'shop.html?lang='+lang,LIST);await measure(page,where,kind,'.rl-p');
   for(const work of ['feiwu-20261206-fenghuangtai&tr=en,ja&type=site','roof-splits-draft-2','roof-splits-draft-1']){
    where=at(work.split('&')[0]);await open(page,`edition.html?lang=${lang}&work=${work}`,PRODUCT);if(work!=='roof-splits-draft-2')await measure(page,where,kind,'#save-line');
    await page.locator('#save-line').click();await page.locator('#bag-dialog').waitFor({state:'visible',timeout:30000});
   }
   where=at('bag');
   // What is bought goes by one name in the bag, at the till and in the order, and two drafts of one poem by two.
   const called=(lines,name,note)=>page.locator(lines).evaluateAll((all,[name,note])=>all.map(line=>{const head=line.querySelector(name),more=note&&line.querySelector(note);return [[...head.childNodes].filter(n=>n.nodeType===3).map(n=>n.data).join('').trim(),more?more.textContent:''];}),[name,note]);
   const bought=await called('.bag-line','h3','.bag-preface');assert.equal(new Set(bought.map(String)).size,bought.length,where+': two lines of the bag read alike');
   await measure(page,where,kind,'#to-checkout');await page.locator('#to-checkout').click();await page.locator('#checkout-dialog').waitFor({state:'visible'});
   where=at('till');assert.deepEqual(await called('.checkout-line','span','small:not(.micro)'),bought,where+': by the names in the bag');await measure(page,where,kind,'#place-order');await page.locator('#place-order').click();
   await page.waitForFunction(()=>window.poetryShop?.snapshot().orders.length===1&&document.querySelector('.order-strip-proof img')?.naturalWidth>0,null,{timeout:40000});
   where=at('order');assert.deepEqual(await called('.order-lines li','span','small:not(.micro)'),bought,where+': by the names in the bag');await measure(page,where,kind,'.order-strip-proof img');
  }catch(error){throw new Error(`${where}: ${error.message}\n${await tell()}\nout of place until then:\n${gathered(measured)||'nothing'}`);}
  await page.context().close();
 }));
 await other.close();
 assert.equal(measured.length,0,`${measured.length} places out of line\n${gathered(measured)}`);
 console.log('list, product, bag, till and order hold at nine widths, seven languages, four reading settings, in Chromium and WebKit, with and without a scrollbar, and set in whole pixels');

 // ── one poem: the sum in the open, options at the price they say, drafts side by side ──
 for(const [lang,width] of [['en',390],['zh-Hant',1440],['zh-Hans',390],['ja',1024],['de',1440],['fr',390],['ru',390]]){
  const context=await browser.newContext({viewport:{width,height:900},locale:lang}),page=await context.newPage(),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  // Both pages name the work they belong to on the first screen, and lead to its own page.
  const named=async(link,where)=>{
   const {text,path,foot}=await page.locator(link).evaluate(a=>({text:a.textContent,path:a.pathname,foot:a.getBoundingClientRect().bottom+scrollY}));
   assert(text.includes(WORK[lang]||'Poetry Voucher'),`${lang} ${where}: “${text}” names the work`);assert.equal(path,home(lang)+'poetry-voucher/');assert(foot<=900,`${lang} ${where}: on the first screen`);
  };
  await open(page,'shop.html?lang='+lang,LIST);await named('.rl-say a','list');
  const line=page.locator('.shop-line[data-work="roof-splits-draft-1"]'),name=await line.locator('b').textContent(),listed=plain(await line.locator('.rl-p').textContent());
  await line.click();await page.waitForURL(/\/poetry-voucher\/edition\.html\?/);await page.waitForFunction(PRODUCT,null,{timeout:30000});
  assert.equal(await page.locator('#edition-name').textContent(),name,lang+': the page is headed as the line was');await named('.it-from [data-site="about"]','product');
  if(lang.startsWith('zh')){
   for(const across of [320,390,900,1100,1440]){
    await page.setViewportSize({width:across,height:900});
    assert.deepEqual(await page.evaluate(()=>works.map(work=>{headProduct(work.id,SITE_LABELS[uiLocale]);const name=document.getElementById('edition-name');return [name.textContent,name.getBoundingClientRect().width/parseFloat(getComputedStyle(name).fontSize)];}).filter(([,columns])=>columns>1.9)),[],`${lang} @ ${across}: every name stands in one column`);
   }
   await page.evaluate(()=>headProduct('roof-splits-draft-1',SITE_LABELS[uiLocale]));await page.setViewportSize({width,height:900});
  }
  const sum=async()=>(await page.locator('#edition-sum b').allTextContents()).map(plain),total=async()=>plain(await page.locator('#editor-price').textContent());
  const till=await page.evaluate(()=>{const read=id=>{const q=quotePoem(works.find(work=>work.id===id).poem,'','bitmap');return [q.characters*TARIFF.character,q.lines*TARIFF.line,q.stanzas*TARIFF.stanza,q.base,q.weighted,q.edition];};return [read('roof-splits-draft-1'),read('roof-splits-draft-2'),TARIFF.addOn];});
  const [first,second,extra]=till;
  assert.equal(first[0]+first[1]+first[2]+first[3],first[4],'counts at their rates and the base make the sum');
  assert(first[5]>=first[4]&&first[5]-first[4]<100&&first[5]%100===99,'and the sum goes up to the next 99p');
  assert.deepEqual(await sum(),first.map(n=>money(lang,n)),lang+': the sum is added up in the open');
  assert.equal(await total(),listed,lang+': the page asks what the list says');
  assert.equal(listed,money(lang,first[5]));
  assert.equal(await page.locator('#translation-options input:checked').count(),0,lang+': no paid translation is chosen for the reader');
  assert.equal(await page.locator('#original-script').inputValue(),lang==='zh-Hans'?'zh-Hans':'zh-Hant');
  // Each option is in the open under what it costs, and costs that.
  for(const id of ['cap-font','cap-translations'])assert(plain(await page.locator('#'+id).textContent()).includes(money(lang,extra)),`${lang}: #${id} says what it adds`);
  await page.locator('#font-pick input[value="site"]').check({force:true});assert.equal(await total(),money(lang,first[5]+extra),lang+': the website typefaces cost what they say');
  await page.locator('#translation-options input[value="ja"]').check({force:true});assert.equal(await total(),money(lang,first[5]+2*extra),lang+': a translation costs what it says');
  await page.locator('#size-pick input[value="26"]').check({force:true});assert.equal(await total(),money(lang,first[5]+2*extra),lang+': a larger size costs nothing');
  const other=lang==='zh-Hans'?'zh-Hant':'zh-Hans';
  await page.locator(`#original-script-pick input[value="${other}"]`).check({force:true});assert.equal(await total(),money(lang,first[5]+2*extra),lang+': the other script costs nothing');
  // The second draft: fewer characters, a lower price, and everything chosen stays chosen.
  const chosen=()=>page.evaluate(()=>[document.getElementById('original-script').value,[...document.querySelectorAll('#translation-options input:checked')].map(i=>i.value),font.value,size.value]);
  const kept=await chosen();assert.deepEqual(kept,[other,['ja'],'site','26']);
  await page.locator('#edition-drafts a[data-work="roof-splits-draft-2"]').click();
  assert.equal(new URL(page.url()).searchParams.get('work'),'roof-splits-draft-2');assert.equal(await page.locator('#edition-drafts [aria-current]').getAttribute('data-work'),'roof-splits-draft-2');
  assert.deepEqual(await sum(),second.map(n=>money(lang,n)),lang+': the second draft has a sum of its own');assert.equal(await total(),money(lang,second[5]+2*extra));assert(second[5]<first[5]);
  assert.deepEqual(await chosen(),kept,lang+': changing the draft keeps the choices');
  await page.reload();await page.waitForFunction(PRODUCT,null,{timeout:30000});assert.deepEqual(await chosen(),kept,lang+': and so does reloading');
  await page.locator('#font-pick input[value="bitmap"]').check({force:true});await page.locator('#translation-options input[value="ja"]').uncheck({force:true});
  await page.locator('#save-line').click();await page.locator('#bag-dialog').waitFor({state:'visible',timeout:30000});assert.equal(await page.locator('#bag-count').textContent(),'1');
  if(lang==='en')assert((await page.locator('.bag-footer').innerText()).includes('fictional'));
  await page.locator('#to-checkout').click();await page.locator('#place-order').click();
  await page.waitForURL(/order\.html/,{timeout:40000});await page.waitForFunction(()=>window.poetryShop?.snapshot().orders.length===1,null,{timeout:30000});
  assert.equal((await page.evaluate(()=>poetryShop.snapshot().orders[0].total)),second[5]);
  assert(await page.locator('.shop-doors [data-order-link]').isVisible(),'the orders link appears once this tab has an order');
  const payment=await page.locator('.order-record [data-order-field="payment"]').textContent();
  assert(payment.includes({en:'Simulated payment','zh-Hant':'模擬付款','zh-Hans':'模拟付款',ja:'模擬決済',de:'Simulierte Zahlung',fr:'Paiement simulé',ru:'Имитация оплаты'}[lang]),payment);
  const when=await page.locator('.order-record [data-order-field="meta"]').textContent();assert.match(when,/(^|\D)[012]\d:[0-5]\d\u2003/,lang+': the hour of an order is one of twenty-four: '+when);
  if(lang.startsWith('zh')){
   const cdp=await context.newCDPSession(page);await cdp.send('DOM.enable');await cdp.send('CSS.enable');
   const {root}=await cdp.send('DOM.getDocument'),{nodeIds}=await cdp.send('DOM.querySelectorAll',{nodeId:root.nodeId,selector:'.order-record [data-order-field]'});assert(nodeIds.length>2);
   for(const nodeId of nodeIds)for(const face of (await cdp.send('CSS.getPlatformFontsForNode',{nodeId})).fonts)assert(face.isCustomFont,`${lang}: ${face.familyName} lends an order what the page's own face lacks, ${face.glyphCount} in all`);
  }
  const pending=page.waitForEvent('download');await page.locator('.order-record a').first().click();
  assert((await readFile(await (await pending).path())).toString('latin1').startsWith('%PDF-1.4'));
  await page.locator('#keep-shopping').click();await page.waitForFunction(LIST);assert.equal(await page.locator('.shop-line:visible').count(),works.length);
  assert.deepEqual(errors,[],lang+' page errors');await context.close();
  console.log(lang+': the sum, the options, the drafts, an order and its PDF OK');
 }
 // An address from the shop's former shelves opens where that shelf's first poem stands.
 for(const shelf of new Set(works.map(work=>work.shelf))){
  const page=await browser.newPage({viewport:{width:390,height:844}}),id=works.find(work=>work.shelf===shelf).id;
  await open(page,'shop.html?lang=en&collection='+shelf,LIST);
  await page.waitForFunction(id=>{const r=document.getElementById('work-choose-'+id)?.getBoundingClientRect();return r&&r.top>=0&&r.bottom<=innerHeight;},id,{timeout:5000}).catch(()=>{throw Error('?collection='+shelf+' does not show '+id);});
  await page.close();
 }
 console.log('pv-configuratorcheck: price list, open sum, options, drafts and former shelf addresses OK');
}finally{await browser.close();server.kill();}
