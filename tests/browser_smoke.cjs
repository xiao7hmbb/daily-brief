const { chromium } = require('playwright');
const path=require('path');
(async()=>{
 const browser=await chromium.launch({headless:true,args:['--no-sandbox','--allow-file-access-from-files']});
 try{
  const page=await browser.newPage({viewport:{width:390,height:844},deviceScaleFactor:1,isMobile:true,hasTouch:true});
  const errors=[];page.on('pageerror',e=>errors.push(String(e)));
  await page.goto('file://'+path.resolve('site/index.html'));
  await page.waitForSelector('#market > div',{timeout:10000});
  const features=await page.evaluate(()=>JSON.parse(document.getElementById('payload').textContent).features||{});
  const groceriesOn=features.groceries!==false,fuelOn=features.fuel!==false;
  if(!groceriesOn&&(await page.locator('#jumpGroceries').isVisible()||await page.locator('#groceries-section').isVisible()||await page.locator('#grocerynews .offercard').count()))throw Error('Paused grocery section was exposed');
  if(!fuelOn&&(await page.locator('#fuelPlanner').isVisible()||await page.locator('#fuelSearch').evaluate(b=>b.form.onsubmit!==null)))throw Error('Paused fuel planner was initialized');
  const info=await page.evaluate(()=>{
   const p=JSON.parse(document.getElementById('payload').textContent);
   const allHeadlines='#news-section .headline,#groceries-section .offercard[data-observation-only="false"] .headline,#deals-section .headline';
   const links=[...document.querySelectorAll(allHeadlines)];
   const deep=p.articles.filter(a=>a.category==='消费折扣'&&Number.isFinite(a.deal?.price)&&Math.round(a.deal.price*100)>=2000&&Number.isFinite(a.deal?.regular_price)&&Math.round(a.deal.saving_cad*100)*2>Math.round(a.deal.regular_price*100)).sort((a,b)=>(b.deal.saving_cad/b.deal.regular_price-a.deal.saving_cad/a.deal.regular_price)||b.deal.saving_cad-a.deal.saving_cad);
   const deepLinks=[...document.querySelectorAll('#deepnews .headline')];
   const deepOK=deepLinks.length===deep.length&&deepLinks.every((a,i)=>a.textContent===deep[i].title&&a.tagName==='A'&&/^https?:/.test(a.href))&&document.getElementById('deep-deals').classList.contains('hidden')===!deep.length&&!!(document.getElementById('deep-deals').compareDocumentPosition(document.getElementById('news-section'))&Node.DOCUMENT_POSITION_FOLLOWING)&&document.querySelectorAll('#deepnews .deeppercent').length===deep.length;
   const groceries=p.articles.filter(a=>a.category==='消费折扣'&&a.deal?.product_category==='Groceries');
   const other=p.articles.filter(a=>a.category==='消费折扣'&&a.deal?.product_category!=='Groceries');
   const sectionMatches=(id,rows)=>{const actual=[...document.querySelectorAll(id+' :not([data-observation-only="true"]).offercard .headline')].map(a=>JSON.stringify([a.textContent,a.href])).sort();const expected=rows.map(a=>JSON.stringify([a.title,new URL(a.url).href])).sort();return JSON.stringify(actual)===JSON.stringify(expected)};
   const splitOK=sectionMatches('#groceries-section',groceries)&&sectionMatches('#deals-section',other)&&!Array.from(document.querySelectorAll('#dealnav option')).some(b=>b.textContent.startsWith('Groceries ·'))&&document.querySelector('#deals-section h2').textContent==='Other Deals'&&document.querySelector('#groceries-section h2').textContent==='Groceries';
   const isBestBuy=a=>[a.source,a.deal?.retailer,a.deal?.seller].some(v=>/\bbest\s*buy\b/i.test(v||''))||/^\[\s*best\s*buy\b/i.test(a.title);
   const bestBuyGroceries=groceries.filter(isBestBuy).length,bestBuyOther=other.filter(isBestBuy).length;
   return {splitOK,groceryCount:groceries.length,otherCount:other.length,deepOK,deepCount:deep.length,stories:p.articles.length,originalTitles:links.every(a=>p.articles.some(x=>x.title===a.textContent)),headlines:links.length,links:links.every(a=>a.tagName==='A'&&/^https?:/.test(a.href)),cols:getComputedStyle(document.getElementById('news')).gridTemplateColumns.trim().split(/\s+/).length,market:document.getElementById('market').innerText,panels:document.querySelectorAll('#market > div').length,changes:document.querySelectorAll('#market .changegrid').length,groupCount:document.querySelectorAll('#groupnav option').length,summaryCount:document.querySelectorAll('.summary,dialog').length,marketFirst:!!(document.getElementById('market').compareDocumentPosition(document.getElementById('groupnav'))&Node.DOCUMENT_POSITION_FOLLOWING),dealPrices:document.querySelectorAll('#deals-section .dealprices,#groceries-section .offercard[data-observation-only="false"] .dealprices').length,historyCards:document.querySelectorAll('#deals-section details.pricehistory,#groceries-section .offercard[data-observation-only="false"] details.pricehistory').length,expectedHistoryCards:[...groceries,...other].filter(a=>!a.deal?.reference_only&&a.deal?.kind!=='Deal lead'&&a.deal?.history_key&&Number.isFinite(a.deal?.observations)).length,referenceOK:[...document.querySelectorAll('.offercard[data-reference-only="true"]')].every(c=>c.textContent.includes('Unverified · Reference only')&&!c.querySelector('.pricehistory,[data-action="watch"],[data-action="basket"]')),emptyOK:(p.features?.groceries===false||groceries.length>0||document.querySelector('#grocerynews .empty')?.textContent.includes('No recorded grocery prices'))&&(other.length>0||document.querySelector('#dealnews .empty')?.textContent.includes('No qualifying other offers')),dealCount:p.articles.filter(a=>a.category==='消费折扣').length,newsCount:p.articles.filter(a=>a.category!=='消费折扣').length,newsDealCards:document.querySelectorAll('#news-section .dealprices').length,dealHeadlines:document.querySelectorAll('#deals-section .headline,#groceries-section .offercard[data-observation-only="false"] .headline').length,dealCols:getComputedStyle(document.getElementById('dealnews')).gridTemplateColumns.trim().split(/\s+/).length,dealCategories:p.articles.filter(a=>a.category==='消费折扣').every(a=>Boolean(a.deal?.product_category)),validPrices:p.articles.filter(a=>a.category==='消费折扣').every(a=>Number.isFinite(a.deal?.price)&&Number.isFinite(a.deal?.regular_price)&&Number.isFinite(a.deal?.saving_cad)&&Math.round(a.deal.saving_cad*100)*100>Math.round(a.deal.regular_price*100)*15),bestBuyGroceries,bestBuyOther,overflow:document.documentElement.scrollWidth>window.innerWidth+1};
  });
  if(!info.referenceOK||!info.splitOK||!info.deepOK||info.bestBuyOther>20||info.bestBuyGroceries>40||info.historyCards!==info.expectedHistoryCards||!info.emptyOK||!info.marketFirst||!info.validPrices||info.dealPrices!==info.dealCount||info.newsCount>35||info.groceryCount>200||info.otherCount>100||info.dealCount>300||info.newsDealCards!==0||info.dealHeadlines!==info.dealCount||info.dealCols!==2||!info.dealCategories||info.stories>335||!info.originalTitles||info.cols!==2||info.overflow||info.panels!==3||info.changes!==3||info.groupCount!==6||!info.market.includes('CAD/CNY')||!info.market.includes('CAD/USD')||info.market.includes('USD/CNY')||info.market.includes('USD/oz')||info.headlines!==info.stories||!info.links||info.summaryCount)throw Error(JSON.stringify(info));
  // Primary navigation is an exclusive view filter, not an anchor jump.
  for(const [button,panel] of [['jumpNews','news-section'],['jumpDeep','deep-deals'],...(groceriesOn?[['jumpGroceries','groceries-section']]:[]),['jumpDeals','deals-section']]){
   await page.locator('#'+button).click();
   const visible=await page.evaluate(()=>['news-section','deep-deals','groceries-section','deals-section'].filter(id=>!document.getElementById(id).classList.contains('hidden')));
   if(JSON.stringify(visible)!==JSON.stringify([panel])||await page.locator('#'+button).getAttribute('aria-pressed')!=='true')throw Error('Exclusive view mismatch: '+button+' '+JSON.stringify(visible));
   const showNews=panel==='news-section';
   if(await page.locator('#groupnav').isVisible()!==showNews||await page.locator('#nav').isVisible()!==showNews)throw Error('News controls visibility mismatch');
   if(!await page.locator('#market').isVisible())throw Error('Market panel hidden');
  }
  await page.locator('#showAll').click();
  if(!await page.locator('#news-section').isVisible()||await page.locator('#groceries-section').isVisible()!==groceriesOn||!await page.locator('#deals-section').isVisible()||await page.locator('#deep-deals').isVisible()!==Boolean(info.deepCount))throw Error('All view restore failed');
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
   if(root==='grocerynews')await page.getByRole('button',{name:new RegExp('^'+rows[0].cat+' · ')}).click();
   else await page.locator('#'+cat).selectOption(rows[0].cat);
   const joint=await page.locator('#'+root+' .offercard').evaluateAll((cards,x)=>cards.length>0&&cards.every(c=>c.dataset.category===x.cat&&c.dataset.retailer===x.ret),{cat:rows[0].cat,ret:r});
   if(!joint)throw Error('Combined filters mismatch');await page.locator('#'+reset).click();
  }
  if(await page.evaluate(()=>document.documentElement.scrollWidth>window.innerWidth+1))throw Error('Grouping controls overflow mobile viewport');
  const images=await page.evaluate(async()=>{const imgs=[...document.querySelectorAll('.productimage')].filter(i=>i.closest('.offercard')?.dataset.observationOnly!=='true');const urls=[...new Set(imgs.map(i=>i.src))];const ok=await Promise.all(urls.map(url=>new Promise(resolve=>{const i=new Image();i.onload=()=>resolve(i.naturalWidth>0);i.onerror=()=>resolve(false);i.src=url})));return {count:imgs.length,ok:ok.every(Boolean)&&imgs.every(i=>i.loading==='lazy'&&i.getAttribute('src').startsWith('assets/products/'))}});
  if(!images.ok||images.count!==info.dealCount+info.deepCount)throw Error('Local images '+JSON.stringify(images));
  for(const [root,cat,sort,deep,reset,count] of [['dealnews','dealnav','dealSort','dealDeep','dealReset',info.otherCount]]){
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
   await card.evaluate(node=>{const group=node.closest('.grocery-group');if(group)group.open=true});
   await card.locator('[data-action="watch"]').click();await card.locator('[data-action="basket"]').click();
   if(groceriesOn){
    await page.locator('#jumpGroceries').click();
    if(await page.locator('#groceryCartCount').textContent()!=='1')throw Error('Grocery cart did not track additions');
    await page.locator('#groceryCart').click();
   }else{
    await page.locator('#myBriefToggle').click();
    await page.locator('[data-brief="basket"]').click();
   }
   if(!await page.locator('#briefContent .basket-total').isVisible())throw Error('Grocery cart did not open the shopping list');
   await page.locator('[data-brief="watch"]').click();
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
  const dates=await page.locator('#archiveDate option').allTextContents();
  if(dates[0]!=='No archive'&&(!dates.every(v=>/^\d{4}-\d{2}-\d{2} · \d+ news stories$/.test(v))||new Set(dates.map(v=>v.slice(0,10))).size!==dates.length))throw Error('Archive date options should show one news count per date');
  if(!groceriesOn&&dates.length>1){
   const archive=page.locator('#archiveDate');
   const prior=await archive.locator('option').nth(1).getAttribute('value');
   await archive.selectOption(prior);
   await page.waitForFunction(()=>document.getElementById('archiveStatus').textContent.startsWith('Reading '));
   if(await page.locator('#groceries-section').isVisible()||await page.locator('#deepnews .offercard[data-category="Groceries"]').count())throw Error('Archive exposed paused grocery deals');
   await page.locator('#latest').click();
  }
  await page.emulateMedia({reducedMotion:'reduce'});
  await page.locator('#scrollBottom').click();
  await page.waitForFunction(()=>Math.abs((document.scrollingElement.scrollHeight-document.scrollingElement.clientHeight)-window.scrollY)<=2,{},{timeout:5000});
  await page.locator('#scrollTop').click();
  await page.waitForFunction(()=>window.scrollY<=2,{},{timeout:5000});
  if(!await page.locator('#scrollBottom').isVisible()||!await page.locator('#scrollTop').isVisible())throw Error('Scroll controls unavailable');
  const selectedSection=groceriesOn?'#groceries-section':'#deals-section';
  await page.locator(groceriesOn?'#jumpGroceries':'#jumpDeals').click();
  await page.locator('#scrollBottom').click();
  await page.waitForFunction(()=>Math.abs((document.scrollingElement.scrollHeight-document.scrollingElement.clientHeight)-window.scrollY)<=2,{},{timeout:5000});
  await page.locator('#scrollTop').click();
  await page.waitForFunction(()=>window.scrollY<=2,{},{timeout:5000});
  if(!await page.locator(selectedSection).isVisible()||await page.locator('#news-section').isVisible())throw Error('Scroll changed active filter');
  await page.evaluate(()=>{const original=window.fetch;window.fetch=(url,opts)=>String(url).includes('_refresh=')?Promise.reject(new Error('simulated offline')):original(url,opts)});
  await page.locator('#refreshBriefButton').click();
  await page.waitForFunction(()=>document.getElementById('refreshStatus').textContent.includes('Keeping this edition'));
  if(await page.locator('#refreshBriefButton').isDisabled())throw Error('Refresh control stuck');
  if(!await page.locator(selectedSection).isVisible())throw Error('Refresh failure changed active view');
  if(fuelOn){
  await page.evaluate(()=>{
   const original=window.fetch;
   Object.defineProperty(navigator,'geolocation',{value:{getCurrentPosition:ok=>ok({coords:{latitude:43.7,longitude:-79.4}})}});
   window.fetch=(url,options)=>{
    const link=String(url);
    if(link.includes('openfuel.ca/api/v1/stations')){
     const station=(name,price,lon)=>({name,latitude:43.66,longitude:lon,prices:{regular:price},observedAt:{regular:new Date().toISOString()}});
     const mode=new URL(url).searchParams.get('fuel');
     if(mode==='diesel')return Promise.resolve(new Response('',{status:429}));
     const all=[station('Far Station',1400,-79.2),station('Close Station',1500,-79.38),station('Unpriced Station',null,-79.35)];
     all[2].prices.premium=1739;
     all[2].observedAt.premium=new Date(Date.now()-48*3600000).toISOString();
     return Promise.resolve(new Response(JSON.stringify({is_demo:false,currency:'CAD',unit:'L',stations:all})));
    }
    if(link.includes('routing.openstreetmap.de/'))return Promise.resolve(new Response(JSON.stringify({code:'Ok',distances:[[0,30000,1400],[30000,0,28000],[1600,28000,0]]})));
    return original(url,options);
   };
  });
  await page.locator('#fuelPlanner > summary').click();
  await page.locator('#fuelUseAreaPosition').click();
  if(await page.locator('#fuelArea').inputValue()!=='43.700000, -79.400000'||await page.locator('#fuelStart').inputValue())throw Error('Current area changed the departure field');
  await page.locator('#fuelUsePosition').click();
  if(await page.locator('#fuelStart').inputValue()!=='43.700000, -79.400000')throw Error('Current departure was not set');
  await page.locator('#fuelStart').fill('43.65, -79.38');
  await page.locator('#fuelSaveStart').click();
  if(await page.evaluate(()=>localStorage.getItem('daily-brief-fuel-start'))!=='43.65, -79.38')throw Error('Default departure not saved');
  await page.locator('#fuelSearch').click();
  await page.locator('#fuelResults .fuel-summary').waitFor();
  const highlights=await page.locator('#fuelResults .fuel-highlight').allTextContents();
  if(!highlights[0]?.includes('Far Station')||!highlights[1]?.includes('Close Station')||!(await page.locator('#fuelResults').textContent()).includes('3.0 km'))throw Error('Gas rankings or directional round-trip distances incorrect');
  await page.locator('#fuelGrade').selectOption('premium');
  await page.locator('#fuelSearch').click();
  await page.locator('#fuelResults .fuel-station').first().waitFor();
  if(await page.locator('#fuelResults .fuel-station').count()!==3||!(await page.locator('#fuelStatus').textContent()).includes('No premium prices'))throw Error('Stations disappeared when fresh prices were missing');
  const oldPrice=page.locator('#fuelResults .fuel-station').filter({hasText:'Unpriced Station'});
  if(!(await oldPrice.textContent()).includes('173.9¢/L · older report')||await page.locator('#fuelResults .fuel-highlight').count())throw Error('Older pump prices entered the current ranking or were hidden');
  if(await page.getByRole('link',{name:'Check this station on Google Maps'}).count()!==3)throw Error('Missing per-station Google Maps entry');
  await page.locator('#fuelGrade').selectOption('diesel');
  await page.locator('#fuelSearch').click();
  await page.getByRole('link',{name:'View search area on OpenStreetMap'}).waitFor();
  if(!(await page.locator('#fuelStatus').textContent()).includes('too many requests'))throw Error('Rate limit was confused with missing prices');
  if(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1))throw Error('Fuel planner overflows mobile viewport');
  await page.locator('#fuelClearStart').click();
  if(await page.evaluate(()=>localStorage.getItem('daily-brief-fuel-start'))!==null)throw Error('Departure default was not cleared');
  }
  if(errors.length)throw Error(errors.join('\n'));
  if(groceriesOn){
  // Inject recorded prices independently of the live edition and its selection.
  const groceriesPage=await browser.newPage({viewport:{width:390,height:844},deviceScaleFactor:1,isMobile:true,hasTouch:true});
  await groceriesPage.addInitScript(()=>{
   const fetchPage=window.fetch;
   window.fetch=(url,options)=>{
    if(String(url)!=='price-index.json')return fetchPage(url,options);
    const edition=JSON.parse(document.getElementById('payload').textContent);
    const date=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Taipei',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date(edition.updated_at));
    const previous=new Date(Date.parse(date)-86400000).toISOString().slice(0,10);
    const fixture={title:'Fresh bone-in chicken thighs',url:'https://www.farmboy.ca/weekly-flyer-specials/',source:'Farm Boy',retailer:'Farm Boy',source_type:'grocery_listing',price:4.99,price_unit:'lb',package_size:'Variable weight',location:'Toronto fixture',date,observed_at:edition.updated_at,points:[[date,4.99]]};
    return Promise.resolve(new Response(JSON.stringify({updated_at:edition.updated_at,observation_date:date,comparable:{'fixture-gtin':['fixture','fixture2','fixture3']},items:{
     fixture:{...fixture,gtin:'fixture-gtin',package_size:'454 g',price_unit:'pack'},
     fixture2:{...fixture,retailer:'No Frills',source:'No Frills',price:9.99,price_unit:'kg',gtin:'fixture-gtin'},
     fixture3:{...fixture,retailer:'Loblaws',source:'Loblaws',price:5.49,price_unit:'pack',package_size:'454 g',gtin:'fixture-gtin'},
     bagel:{...fixture,title:'COUNTRY HARVEST BREAD OR BAGELS, 450-650 G',package_size:'450–650 g',price_unit:'pack'},
     availableBread:{...fixture,title:'Active flyer bread',package_size:'450 g',price_unit:'each',date:previous,observed_at:previous+'T15:00:00Z',expires_at:new Date(Date.now()+86400000).toISOString()},
     oldBagel:{...fixture,title:'Plain bagels',package_size:'6 pack',price_unit:'pack',date:previous,observed_at:previous+'T15:00:00Z'},
     stale:{...fixture,title:'Expired chicken thighs',expires_at:'2000-01-01T00:00:00Z'},
    }})));
   };
  });
  await groceriesPage.goto('file://'+path.resolve('site/index.html'));
  await groceriesPage.locator('#jumpGroceries').click();
  await groceriesPage.locator('#grocerySearch').fill('鸡大腿');
  const ordinary=groceriesPage.locator('#grocerynews .offercard[data-observation-only="true"]');
  await ordinary.first().waitFor({state:'visible'});
  if(await ordinary.count()!==3||await groceriesPage.locator('#grocerynews .grocery-group').count()!==1)throw Error('Grocery bilingual search lost ordinary prices or split the food group');
  const quotes=await ordinary.allTextContents();
  if(!quotes.some(q=>q.includes('C$4.99 / pack')&&q.includes('Toronto fixture'))||!quotes.some(q=>q.includes('C$9.99/kg'))||quotes.some(q=>q.includes('% off')))throw Error('Recorded grocery quotes have inconsistent units or discount labels');
  const comparisons=await groceriesPage.locator('#grocerynews .grocery-comparison').allTextContents();
  if(comparisons.length!==1||!comparisons[0].includes('Farm Boy C$4.99')||!comparisons[0].includes('Loblaws C$5.49')||comparisons[0].includes('No Frills'))throw Error('Grocery comparison mixed incompatible units or excluded comparable quotes');
  await groceriesPage.locator('#grocerySearch').fill('chicken thighs');
  if(await ordinary.count()!==3)throw Error('English search did not find the same grocery prices');
  await groceriesPage.locator('#groceryOnlyDeals').check();
  if(await ordinary.count())throw Error('Deals only includes regular grocery prices');
  await groceriesPage.locator('#groceryOnlyDeals').uncheck();
  if(await ordinary.count()!==3)throw Error('Regular grocery prices did not return');
  await groceriesPage.locator('#grocerySearch').fill('active flyer bread');
  const flyer=ordinary.filter({hasText:'Active flyer bread'});
  if(!await flyer.isVisible()||!(await flyer.textContent()).includes('Last observed'))throw Error('An active flyer quote disappeared the day after recording');
  await groceriesPage.locator('#grocerySearch').fill('bagels');
  const bagelGroup=groceriesPage.locator('#grocerynews .grocery-group').filter({has:groceriesPage.locator('summary strong',{hasText:/^Bagels$/})});
  await bagelGroup.waitFor();
  if(!await groceriesPage.getByRole('button',{name:/^Bakery · [1-9]/}).count())throw Error('Bakery category is missing its count');
  await groceriesPage.getByRole('button',{name:'Collapse all',exact:true}).click();
  if(await bagelGroup.locator('.headline').first().isVisible())throw Error('Collapse all left listings visible');
  await groceriesPage.getByRole('button',{name:'Expand all',exact:true}).click();
  if(!await bagelGroup.getByText('450–650 g',{exact:true}).isVisible())throw Error('Expanded bagels did not show the size');
  await groceriesPage.locator('#groceryRecent').check();
  const previous=bagelGroup.locator('.offercard').filter({hasText:'Last observed'});
  if(await previous.count()!==1||await previous.locator('[data-action="basket"],[data-action="watch"]').count())throw Error('Historical quote appeared as a current shopping option');
  if(await groceriesPage.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1))throw Error('Grocery group overflows mobile viewport');
  await groceriesPage.close();
  }
  console.log('Mobile title-only browser test passed:',JSON.stringify(info));
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
