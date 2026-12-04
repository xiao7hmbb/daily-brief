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
   const links=[...document.querySelectorAll('#news-section .headline,#groceries-section .headline,#deals-section .headline')];
   const deep=p.articles.filter(a=>a.category==='消费折扣'&&Number.isFinite(a.deal?.price)&&Math.round(a.deal.price*100)>=2000&&Number.isFinite(a.deal?.regular_price)&&Math.round(a.deal.saving_cad*100)*2>Math.round(a.deal.regular_price*100)).sort((a,b)=>(b.deal.saving_cad/b.deal.regular_price-a.deal.saving_cad/a.deal.regular_price)||b.deal.saving_cad-a.deal.saving_cad);
   const deepLinks=[...document.querySelectorAll('#deepnews .headline')];
   const deepOK=deepLinks.length===deep.length&&deepLinks.every((a,i)=>a.textContent===deep[i].title&&a.tagName==='A'&&/^https?:/.test(a.href))&&document.getElementById('deep-deals').classList.contains('hidden')===!deep.length&&!!(document.getElementById('deep-deals').compareDocumentPosition(document.getElementById('news-section'))&Node.DOCUMENT_POSITION_FOLLOWING)&&document.querySelectorAll('#deepnews .deeppercent').length===deep.length;
   const groceries=p.articles.filter(a=>a.category==='消费折扣'&&a.deal?.product_category==='Groceries');
   const other=p.articles.filter(a=>a.category==='消费折扣'&&a.deal?.product_category!=='Groceries');
   const sectionMatches=(id,rows)=>{const actual=[...document.querySelectorAll(id+' .headline')].map(a=>JSON.stringify([a.textContent,a.href])).sort();const expected=rows.map(a=>JSON.stringify([a.title,new URL(a.url).href])).sort();return JSON.stringify(actual)===JSON.stringify(expected)};
   const splitOK=sectionMatches('#groceries-section',groceries)&&sectionMatches('#deals-section',other)&&!Array.from(document.querySelectorAll('#dealnav option')).some(b=>b.textContent.startsWith('Groceries ·'))&&document.querySelector('#deals-section h2').textContent==='Other Deals'&&document.querySelector('#groceries-section h2').textContent==='Groceries';
   return {splitOK,groceryCount:groceries.length,otherCount:other.length,deepOK,deepCount:deep.length,stories:p.articles.length,originalTitles:links.every(a=>p.articles.some(x=>x.title===a.textContent)),headlines:links.length,links:links.every(a=>a.tagName==='A'&&/^https?:/.test(a.href)),cols:getComputedStyle(document.getElementById('news')).gridTemplateColumns.trim().split(/\s+/).length,market:document.getElementById('market').innerText,panels:document.querySelectorAll('#market > div').length,changes:document.querySelectorAll('#market .changegrid').length,groupCount:document.querySelectorAll('#groupnav option').length,summaryCount:document.querySelectorAll('.summary,dialog').length,marketFirst:!!(document.getElementById('market').compareDocumentPosition(document.getElementById('groupnav'))&Node.DOCUMENT_POSITION_FOLLOWING),dealPrices:document.querySelectorAll('#deals-section .dealprices,#groceries-section .dealprices').length,historyCards:document.querySelectorAll('#deals-section details.pricehistory,#groceries-section details.pricehistory').length,expectedHistoryCards:[...groceries,...other].filter(a=>!a.deal?.reference_only&&a.deal?.kind!=='Deal lead'&&a.deal?.history_key&&Number.isFinite(a.deal?.observations)).length,referenceOK:[...document.querySelectorAll('.offercard[data-reference-only="true"]')].every(c=>c.textContent.includes('Unverified · Reference only')&&!c.querySelector('.pricehistory,[data-action="watch"],[data-action="basket"]')),emptyOK:(groceries.length>0||document.querySelector('#grocerynews .empty')?.textContent.includes('No qualifying grocery offers'))&&(other.length>0||document.querySelector('#dealnews .empty')?.textContent.includes('No qualifying other offers')),dealCount:p.articles.filter(a=>a.category==='消费折扣').length,newsCount:p.articles.filter(a=>a.category!=='消费折扣').length,newsDealCards:document.querySelectorAll('#news-section .dealprices').length,dealHeadlines:document.querySelectorAll('#deals-section .headline,#groceries-section .headline').length,dealCols:getComputedStyle(document.getElementById('dealnews')).gridTemplateColumns.trim().split(/\s+/).length,dealCategories:p.articles.filter(a=>a.category==='消费折扣').every(a=>Boolean(a.deal?.product_category)),validPrices:p.articles.filter(a=>a.category==='消费折扣').every(a=>Number.isFinite(a.deal?.price)&&Number.isFinite(a.deal?.regular_price)&&Number.isFinite(a.deal?.saving_cad)&&Math.round(a.deal.saving_cad*100)*100>Math.round(a.deal.regular_price*100)*15),bestBuyCount:p.articles.filter(a=>a.category==='消费折扣'&&([a.source,a.deal?.retailer,a.deal?.seller].some(v=>/\bbest\s*buy\b/i.test(v||''))||/^\[\s*best\s*buy\b/i.test(a.title))).length,overflow:document.documentElement.scrollWidth>window.innerWidth+1};
  });
  if(!info.referenceOK||!info.splitOK||!info.deepOK||info.bestBuyCount*5>info.dealCount||info.historyCards!==info.expectedHistoryCards||!info.emptyOK||!info.marketFirst||!info.validPrices||info.dealPrices!==info.dealCount||info.newsCount>35||info.groceryCount>200||info.otherCount>100||info.dealCount>300||info.newsDealCards!==0||info.dealHeadlines!==info.dealCount||info.dealCols!==2||!info.dealCategories||info.stories>335||!info.originalTitles||info.cols!==2||info.overflow||info.panels!==3||info.changes!==3||info.groupCount!==6||!info.market.includes('CAD/CNY')||!info.market.includes('CAD/USD')||info.market.includes('USD/CNY')||info.market.includes('USD/oz')||info.headlines!==info.stories||!info.links||info.summaryCount)throw Error(JSON.stringify(info));
  // Primary navigation is an exclusive view filter, not an anchor jump.
  for(const [button,panel] of [['jumpNews','news-section'],['jumpDeep','deep-deals'],['jumpGroceries','groceries-section'],['jumpDeals','deals-section']]){
   await page.locator('#'+button).click();
   const visible=await page.evaluate(()=>['news-section','deep-deals','groceries-section','deals-section'].filter(id=>!document.getElementById(id).classList.contains('hidden')));
   if(JSON.stringify(visible)!==JSON.stringify([panel])||await page.locator('#'+button).getAttribute('aria-pressed')!=='true')throw Error('Exclusive view mismatch: '+button+' '+JSON.stringify(visible));
   const showNews=panel==='news-section';
   if(await page.locator('#groupnav').isVisible()!==showNews||await page.locator('#nav').isVisible()!==showNews)throw Error('News controls visibility mismatch');
   if(!await page.locator('#market').isVisible())throw Error('Market panel hidden');
  }
  await page.locator('#showAll').click();
  if(!await page.locator('#news-section').isVisible()||!await page.locator('#groceries-section').isVisible()||!await page.locator('#deals-section').isVisible()||await page.locator('#deep-deals').isVisible()!==Boolean(info.deepCount))throw Error('All view restore failed');
  await page.locator('#dealGroup').selectOption('source');
  const sourceTest=await page.evaluate(()=>{
   const rows=JSON.parse(document.getElementById('payload').textContent).articles.filter(a=>a.category==='消费折扣'&&a.deal?.product_category!=='Groceries');
   const expected=[...new Set(rows.map(retailer))].sort((a,b)=>a.localeCompare(b,'en'));
   const actual=[...document.querySelectorAll('#dealnews .groupheading')].map(h=>h.firstChild.textContent);
   return {ok:JSON.stringify(expected)===JSON.stringify(actual),count:document.querySelectorAll('#dealnews .headline').length}
  });
  if(!sourceTest.ok||sourceTest.count!==info.otherCount)throw Error('Retailer group mismatch');
  await page.locator('#dealReset').click();
  for(const [root,ret,cat,reset,count] of [['grocerynews','grocerynav','groceryCategory','groceryReset',info.groceryCount],['dealnews','dealRetailer','dealnav','dealReset',info.otherCount]]){
   if(!count)continue;
   await page.locator('#'+ret).selectOption({index:1});const r=await page.locator('#'+ret).inputValue();
   const rows=await page.locator('#'+root+' .offercard').evaluateAll(cards=>cards.map(c=>({ret:c.dataset.retailer,cat:c.dataset.category})));
   if(!rows.length||!rows.every(c=>c.ret===r))throw Error('Retailer filter mismatch');
   await page.locator('#'+cat).selectOption(rows[0].cat);
   const joint=await page.locator('#'+root+' .offercard').evaluateAll((cards,x)=>cards.length>0&&cards.every(c=>c.dataset.category===x.cat&&c.dataset.retailer===x.ret),{cat:rows[0].cat,ret:r});
   if(!joint)throw Error('Combined filters mismatch');await page.locator('#'+reset).click();
  }
  if(await page.evaluate(()=>document.documentElement.scrollWidth>window.innerWidth+1))throw Error('Grouping controls overflow mobile viewport');
  const images=await page.evaluate(async()=>{const imgs=[...document.querySelectorAll('.productimage')];const urls=[...new Set(imgs.map(i=>i.src))];const ok=await Promise.all(urls.map(url=>new Promise(resolve=>{const i=new Image();i.onload=()=>resolve(i.naturalWidth>0);i.onerror=()=>resolve(false);i.src=url})));return {count:imgs.length,ok:ok.every(Boolean)&&imgs.every(i=>i.loading==='lazy'&&i.getAttribute('src').startsWith('assets/products/'))}});
  if(!images.ok||images.count!==info.dealCount+info.deepCount)throw Error('Local images '+JSON.stringify(images));
  for(const [root,cat,sort,deep,reset,count] of [['grocerynews','groceryCategory','grocerySort','groceryDeep','groceryReset',info.groceryCount],['dealnews','dealnav','dealSort','dealDeep','dealReset',info.otherCount]]){
   if(!count)continue;
   await page.locator('#'+cat).selectOption({index:1});
   const val=await page.locator('#'+cat).inputValue();
   if(!await page.locator('#'+root+' .offercard').evaluateAll((cards,v)=>cards.length>0&&cards.every(c=>c.dataset.category===v),val))throw Error('Category filter mismatch');
   await page.locator('#'+sort).selectOption('price');
   if(!await page.locator('#'+root+' .offercard').evaluateAll(cards=>cards.every((c,i)=>!i||Number(cards[i-1].dataset.price)<=Number(c.dataset.price))))throw Error('Price order mismatch');
   await page.locator('#'+deep).check();
   if(!await page.locator('#'+root+' .offercard').evaluateAll(cards=>cards.every(c=>Number(c.dataset.discount)>50)))throw Error('Deep filter mismatch');
   await page.locator('#'+reset).click();
   if(await page.locator('#'+root+' .headline').count()!==count)throw Error('Reset mismatch');
  }
  await page.locator('#showAll').click();
  const eligibleCard=page.locator('#groceries-section .offercard[data-reference-only="false"], #deals-section .offercard[data-reference-only="false"]');
  if(await eligibleCard.count()){
   const card=eligibleCard.first();
   await card.locator('[data-action="watch"]').click();await card.locator('[data-action="basket"]').click();
   await page.locator('#myBriefToggle').click();
   if(!await page.locator('#briefContent .brief-entry').count())throw Error('Watchlist empty');
   await page.locator('[data-brief="basket"]').click();if(!await page.locator('#briefContent .brief-entry').count())throw Error('Shopping list empty');
   await page.locator('[data-brief="settings"]').click();await page.getByLabel('Compact mode (hide product illustrations)').check();
   if(!await page.evaluate(()=>document.body.classList.contains('compact-mode')))throw Error('Compact mode failed');
   await page.getByLabel('Compact mode (hide product illustrations)').uncheck();
   await page.locator('#briefClose').click();
  }
  await page.locator('#theme').click();
  if(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1))throw Error('Dark mode overflow');
  await page.locator('#theme').click();
  await page.locator('#archiveToggle').click();if(!await page.locator('#archivebar').isVisible())throw Error('Archive not visible');
  await page.emulateMedia({reducedMotion:'reduce'});
  await page.locator('#scrollBottom').click();
  await page.waitForFunction(()=>Math.abs((document.scrollingElement.scrollHeight-document.scrollingElement.clientHeight)-window.scrollY)<=2,{},{timeout:5000});
  await page.locator('#scrollTop').click();
  await page.waitForFunction(()=>window.scrollY<=2,{},{timeout:5000});
  if(!await page.locator('#scrollBottom').isVisible()||!await page.locator('#scrollTop').isVisible())throw Error('Scroll controls unavailable');
  await page.locator('#jumpGroceries').click();
  await page.locator('#scrollBottom').click();
  await page.waitForFunction(()=>Math.abs((document.scrollingElement.scrollHeight-document.scrollingElement.clientHeight)-window.scrollY)<=2,{},{timeout:5000});
  await page.locator('#scrollTop').click();
  await page.waitForFunction(()=>window.scrollY<=2,{},{timeout:5000});
  if(!await page.locator('#groceries-section').isVisible()||await page.locator('#news-section').isVisible())throw Error('Scroll changed active filter');
  await page.evaluate(()=>{const original=window.fetch;window.fetch=(url,opts)=>String(url).includes('_refresh=')?Promise.reject(new Error('simulated offline')):original(url,opts)});
  await page.locator('#refreshBriefButton').click();
  await page.waitForFunction(()=>document.getElementById('refreshStatus').textContent.includes('Keeping this edition'));
  if(await page.locator('#refreshBriefButton').isDisabled())throw Error('Refresh control stuck');
  if(!await page.locator('#groceries-section').isVisible())throw Error('Refresh failure changed active view');
  if(errors.length)throw Error(errors.join('\n'));
  console.log('Mobile title-only browser test passed:',JSON.stringify(info));
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
