const { chromium } = require('playwright');
const path=require('path');
(async()=>{
 const browser=await chromium.launch({headless:true,args:['--no-sandbox']});
 try{
  const page=await browser.newPage({viewport:{width:390,height:844},deviceScaleFactor:1,isMobile:true,hasTouch:true});
  const errors=[];page.on('pageerror',e=>errors.push(String(e)));
  await page.goto('file://'+path.resolve('site/index.html'));
  await page.waitForSelector('#market > div',{timeout:10000});
  const info=await page.evaluate(()=>{
   const p=JSON.parse(document.getElementById('payload').textContent);
   const links=[...document.querySelectorAll('.headline')];
   return {stories:p.articles.length,originalTitles:links.every(a=>p.articles.some(x=>x.title===a.textContent)),headlines:links.length,links:links.every(a=>a.tagName==='A'&&/^https?:/.test(a.href)),cols:getComputedStyle(document.getElementById('news')).gridTemplateColumns.trim().split(/\s+/).length,market:document.getElementById('market').innerText,panels:document.querySelectorAll('#market > div').length,changes:document.querySelectorAll('#market .changegrid').length,groupCount:document.querySelectorAll('#groupnav button').length,summaryCount:document.querySelectorAll('.summary,dialog').length,overflow:document.documentElement.scrollWidth>window.innerWidth+1};
  });
  if(info.stories>49||!info.originalTitles||info.cols!==2||info.overflow||info.panels!==3||info.changes!==3||info.groupCount!==6||!info.market.includes('CAD/CNY')||!info.market.includes('CAD/USD')||info.market.includes('USD/CNY')||info.market.includes('USD/oz')||info.headlines!==info.stories||!info.links||info.summaryCount)throw Error(JSON.stringify(info));
  await page.locator('#archiveToggle').click();if(!await page.locator('#archivebar').isVisible())throw Error('Archive not visible');
  if(errors.length)throw Error(errors.join('\n'));
  console.log('Mobile title-only browser test passed:',JSON.stringify(info));
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
