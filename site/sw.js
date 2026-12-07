const CACHE='daily-brief-personal-v5';const ROOT=new URL('./',self.location.href);
const core=['./','./index.html','./manifest.webmanifest','./assets/app-icon.svg','./data.json','./price-index.json','./search-index.json'];
self.addEventListener('install',e=>e.waitUntil((async()=>{const c=await caches.open(CACHE);await Promise.all(core.map(async url=>{try{const r=await fetch(new URL(url,ROOT),{cache:'reload'});if(r.ok)await c.put(new URL(url,ROOT),r)}catch{}}));await self.skipWaiting()})()));
self.addEventListener('activate',e=>e.waitUntil((async()=>{for(const key of await caches.keys())if(key.startsWith('daily-brief-')&&key!==CACHE)await caches.delete(key);await self.clients.claim()})()));
self.addEventListener('fetch',e=>{const u=new URL(e.request.url);if(e.request.method!=='GET'||u.origin!==ROOT.origin||!u.pathname.startsWith(ROOT.pathname))return;
 // Manual refresh probes must never fall back to an old cached JSON document.
 if(u.searchParams.has('_refresh'))return;
 const relative=u.pathname.slice(ROOT.pathname.length),nav=e.request.mode==='navigate',staticImage=relative.startsWith('assets/'),eligible=nav||staticImage||/^(?:data|price-index|search-index)\.json$|^archive\/(?:[\d-]+|versions\/\d{4}-\d{2}-\d{2}\/\d{6}-\d{6}-[a-f0-9]{16})\.json$|^manifest\.webmanifest$/.test(relative);
 if(!eligible)return;
 e.respondWith((async()=>{const c=await caches.open(CACHE),key=nav?new URL('./index.html',ROOT):e.request;
  if(staticImage){const cached=await c.match(key);if(cached)return cached}
  try{const r=await fetch(e.request,nav?{cache:'no-store'}:undefined);if(r.ok)await c.put(key,r.clone());return r}catch{const hit=await c.match(key);if(hit)return hit;if(nav){const home=await c.match(new URL('./',ROOT));if(home)return home}return new Response('Not cached. Open Daily Brief online first.',{status:503,headers:{'Content-Type':'text/plain'}})}
 })())
});
