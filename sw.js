// 인터넷이 없을 때를 위한 저장. 화면·데이터는 새 것 우선, 사진은 저장본을 먼저 보여 주고 뒤에서 갱신한다.
const CACHE='mp-v2';
const SHELL=['./','menus.json','prices.json','manifest.json','icon-180-v2.png','icon-192-v2.png','icon-512-v2.png'];
self.addEventListener('install',e=>{e.waitUntil(caches.open(CACHE).then(c=>c.addAll(SHELL)).then(()=>self.skipWaiting()))});
// 같은 주소(github.io)를 쓰는 다른 앱의 저장소는 건드리지 않는다.
self.addEventListener('activate',e=>{e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k.startsWith('mp-')&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim()))});
self.addEventListener('fetch',e=>{
 const req=e.request,url=new URL(req.url);
 if(req.method!=='GET'||url.origin!==location.origin)return;
 const net=()=>fetch(req).then(r=>{if(r.ok){const copy=r.clone();e.waitUntil(caches.open(CACHE).then(c=>c.put(req,copy)))}return r});
 if(url.pathname.includes('/images/')){
  e.respondWith(caches.match(req).then(hit=>{const fresh=net();if(!hit)return fresh;e.waitUntil(fresh.catch(()=>{}));return hit}))}
 else e.respondWith(net().catch(()=>caches.match(req,{ignoreSearch:true}).then(hit=>hit||Response.error())));
});
