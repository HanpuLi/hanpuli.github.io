#!/usr/bin/env node
// What is set upright stands, also for a reader whose own Chinese has no height when it is set so. With the sans-serif
// or the OpenDyslexic option that face would be asked for, and each column would fall in on its first character.
// Exit codes: 0 all stand; 1 something else failed; 3 some have fallen in, or keep the face of the site for no reason.
import {chromium} from '@playwright/test';
import {ownServer} from './own-server.mjs';
import {withFlat} from './flat-face.mjs';

const PORT=20000+process.pid%9000,BASE=`http://127.0.0.1:${PORT}`;
const server=await ownServer(PORT);
const poems=['zhegutian-20260909','manjianghong-2022','feiwu-20261206','september-2026','linjiangxian-20180108','huanxisha-20261020','fengrusong-20181102'];
// The home pages, and poems in every language but simplified Chinese, which sets them in lines.
const pages=['','zh/','zh-hans/','ja/','de/','fr/','ru/'].flatMap((home,i)=>home==='zh-hans/'?[home]:[home,`${home}poetry/jia-yi/`,`${home}poetry/${poems[i]}/`]);
const wrong=[],seen=new Set(pages);let columns=0;
const browser=await chromium.launch();
try{
 // First in a face without height, then in what the system has.
 for(const rule of [':root{--readable-sans:Flat!important}',null]){
  const waiting=[...seen];
  await Promise.all(Array.from({length:4},async()=>{
   const context=await browser.newContext({viewport:{width:1280,height:900},reducedMotion:'reduce'}),page=await context.newPage();
   if(rule)await page.addInitScript(...withFlat(rule));
   await page.route(/\.(jpe?g|webp|avif|png|mp4)$|workers\.dev/,route=>route.abort());
   while(waiting.length){
    const path=waiting.shift();await page.goto(`${BASE}/${path}`,{waitUntil:'domcontentloaded'});
    for(const pref of ['sans','dyslexia',null]){
     const found=await page.evaluate(async pref=>{
      for(const control of document.querySelectorAll('[data-reading-pref]'))if(control.checked!==(control.dataset.readingPref===pref)){control.checked=!control.checked;control.dispatchEvent(new Event('change',{bubbles:true}));}
      for(const part of document.querySelectorAll('details'))part.open=true;
      const frames=()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));await frames();await document.fonts.ready;await frames();
      const fallen=[],kept=document.documentElement.hasAttribute('data-han-own'),needed=!!pref&&!standsUpright('var(--readable-sans)');let upright=0;
      const texts=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
      while(texts.nextNode()){
       const text=texts.currentNode,host=text.parentElement,count=(text.data.match(/[\u3400-\u9fff]/g)||[]).length,style=getComputedStyle(host);
       if(count<2||!style.writingMode.startsWith('vertical')||!host.checkVisibility({visibilityProperty:true}))continue;
       const words=document.createRange();words.selectNodeContents(text);upright++;
       if([...words.getClientRects()].reduce((sum,r)=>sum+r.height,0)<count*parseFloat(style.fontSize)*.5)fallen.push(text.data.trim().slice(0,12));
      }
      return {upright,fallen,kept,needed};
     },pref);
     const where=`${path||'home'} with ${pref||'nothing'} asked for${rule?', in a face without height':''}`;
     columns+=found.upright;if(!found.upright)wrong.push(`${where}: nothing upright to look at`);
     if(found.fallen.length)wrong.push(`${where}: ${found.fallen.length} of ${found.upright} have fallen in, ${found.fallen.slice(0,3).join('; ')}`);
     if(found.kept!==found.needed)wrong.push(`${where}: the face of the site is ${found.kept?'kept for no reason':'not kept'}`);
    }
   }
   await context.close();
  }));
 }
}finally{await browser.close();server.kill();}
if(wrong.length){console.error(`${wrong.slice(0,20).join('\n')}\nuprightcheck: ok=0 code=3 reason=fallen ${wrong.length}`);process.exit(3);}
console.log(`uprightcheck: ${columns} upright lines stand on ${seen.size} pages, in a face without height and in the system's own`);
