// Run the actual generated site in Chromium at a mobile viewport.
const { chromium } = require('playwright');
const path = require('path');
(async () => {
 const browser = await chromium.launch({headless:true,args:['--no-sandbox']});
 try {
  const page=await browser.newPage({viewport:{width:390,height:844},deviceScaleFactor:1,isMobile:true,hasTouch:true});
  const errors=[];
  page.on('pageerror',e=>errors.push(String(e)));
  await page.goto('file://'+path.resolve('site/index.html'));
  await page.waitForSelector('#market > div', {timeout:10000});
  const info=await page.evaluate(()=>{
   const p=JSON.parse(document.getElementById('payload').textContent);
   const cols=getComputedStyle(document.getElementById('news')).gridTemplateColumns.trim().split(/\s+/).length;
   return {stories:p.articles.length,headlines:document.querySelectorAll('.headline').length,cols,market:document.getElementById('market').innerText,overflow:document.documentElement.scrollWidth>window.innerWidth+1};
  });
  if(info.cols!==2||info.overflow||!info.market.includes('CAD/CNY')||info.headlines!==info.stories)throw Error(JSON.stringify(info));
  if(info.stories){
   await page.locator('.headline').first().click();
   if(!await page.locator('#detail').evaluate(d=>d.open))throw Error('Reader did not open');
   await page.locator('#closeDetail').click();
  }
  await page.locator('#archiveToggle').click();
  if(!await page.locator('#archivebar').isVisible())throw Error('Archive not visible');
  if(errors.length)throw Error(errors.join('\n'));
  console.log('Mobile browser smoke test passed:',JSON.stringify(info));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
