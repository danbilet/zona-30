const version='pd30-37d8b627be';
const items=["./", "assets/plate-01.svg", "assets/plate-02.svg", "assets/plate-03.svg", "assets/pulp.jpg", "assets/scales.svg", "assets/symbol.svg", "fonts.css", "index.html", "reader.js", "sheet.css", "type/caveat-cyrillic.woff2", "type/caveat-latin.woff2", "type/ibmplexmono-cyrillic.woff2", "type/ibmplexmono-latin.woff2", "type/ptserif-cyrillic.woff2", "type/ptserif-latin.woff2", "type/robotocondensed-cyrillic.woff2", "type/robotocondensed-latin.woff2"];
self.addEventListener('install', event => event.waitUntil(
  caches.open(version).then(c=>c.addAll(items)).then(()=>self.skipWaiting())
));
self.addEventListener('activate', event => event.waitUntil(
  caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith('pd30-') && k!==version).map(k=>caches.delete(k)))).then(()=>self.clients.claim())
));
self.addEventListener('fetch', event => {
  const request=event.request;
  if(request.method!=='GET'||!request.url.startsWith(self.registration.scope))return;
  event.respondWith(caches.open(version).then(async c=>{
    if(request.mode==='navigate'){
      try{const response=await fetch(request);if(response.ok)return response;}catch{}
    }
    return await c.match(request,{ignoreSearch:true}) || fetch(request);
  }));
});
