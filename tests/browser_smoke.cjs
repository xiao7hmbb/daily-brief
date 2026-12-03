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
   const links=[...document.querySelectorAll('#news-section .headline,#deals-section .headline')];
   const deep=p.articles.filter(a=>a.category==='消费折扣'&&Number.isFinite(a.deal?.regular_price)&&Math.round(a.deal.saving_cad*100)*2>Math.round(a.deal.regular_price*100)).sort((a,b)=>(b.deal.saving_cad/b.deal.regular_price-a.deal.saving_cad/a.deal.regular_price)||b.deal.saving_cad-a.deal.saving_cad);
   const deepLinks=[...document.querySelectorAll('#deepnews .headline')];
   const deepOK=deepLinks.length===deep.length&&deepLinks.every((a,i)=>a.textContent===deep[i].title&&a.tagName==='A'&&/^https?:/.test(a.href))&&document.getElementById('deep-deals').classList.contains('hidden')===!deep.length&&!!(document.getElementById('deep-deals').compareDocumentPosition(document.getElementById('news-section'))&Node.DOCUMENT_POSITION_FOLLOWING)&&document.querySelectorAll('#deepnews .deeppercent').length===deep.length;
   return {deepOK,deepCount:deep.length,stories:p.articles.length,originalTitles:links.every(a=>p.articles.some(x=>x.title===a.textContent)),headlines:links.length,links:links.every(a=>a.tagName==='A'&&/^https?:/.test(a.href)),cols:getComputedStyle(document.getElementById('news')).gridTemplateColumns.trim().split(/\s+/).length,market:document.getElementById('market').innerText,panels:document.querySelectorAll('#market > div').length,changes:document.querySelectorAll('#market .changegrid').length,groupCount:document.querySelectorAll('#groupnav button').length,summaryCount:document.querySelectorAll('.summary,dialog').length,marketFirst:!!(document.getElementById('market').compareDocumentPosition(document.getElementById('groupnav'))&Node.DOCUMENT_POSITION_FOLLOWING),dealPrices:document.querySelectorAll('#deals-section .dealprices').length,historyCards:document.querySelectorAll('#deals-section details.pricehistory').length,dealCount:p.articles.filter(a=>a.category==='消费折扣').length,newsCount:p.articles.filter(a=>a.category!=='消费折扣').length,newsDealCards:document.querySelectorAll('#news-section .dealprices').length,dealHeadlines:document.querySelectorAll('#deals-section .headline').length,dealCols:getComputedStyle(document.getElementById('dealnews')).gridTemplateColumns.trim().split(/\s+/).length,dealCategories:p.articles.filter(a=>a.category==='消费折扣').every(a=>Boolean(a.deal?.product_category)),validPrices:p.articles.filter(a=>a.category==='消费折扣').every(a=>Number.isFinite(a.deal?.price)&&Number.isFinite(a.deal?.regular_price)&&Number.isFinite(a.deal?.saving_cad)&&Math.round(a.deal.saving_cad*100)*100>Math.round(a.deal.regular_price*100)*15),bestBuyCount:p.articles.filter(a=>a.category==='消费折扣'&&([a.source,a.deal?.retailer,a.deal?.seller].some(v=>/\bbest\s*buy\b/i.test(v||''))||/^\[\s*best\s*buy\b/i.test(a.title))).length,overflow:document.documentElement.scrollWidth>window.innerWidth+1};
  });
  if(!info.deepOK||info.bestBuyCount*5>info.dealCount||info.historyCards!==info.dealCount||!info.marketFirst||!info.validPrices||info.dealPrices!==info.dealCount||info.newsCount>35||info.dealCount>100||info.newsDealCards!==0||info.dealHeadlines!==info.dealCount||info.dealCols!==2||!info.dealCategories||info.stories>135||!info.originalTitles||info.cols!==2||info.overflow||info.panels!==3||info.changes!==3||info.groupCount!==6||!info.market.includes('CAD/CNY')||!info.market.includes('CAD/USD')||info.market.includes('USD/CNY')||info.market.includes('USD/oz')||info.headlines!==info.stories||!info.links||info.summaryCount)throw Error(JSON.stringify(info));
  await page.locator('#archiveToggle').click();if(!await page.locator('#archivebar').isVisible())throw Error('Archive not visible');
  if(errors.length)throw Error(errors.join('\n'));
  console.log('Mobile title-only browser test passed:',JSON.stringify(info));
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
