export async function GET(){
  const source = `const SHELL_CACHE = "vyapaaros-shell-v1";
self.addEventListener("install",event=>{
  event.waitUntil(caches.open(SHELL_CACHE).then(c=>c.addAll(["/icon.svg","/manifest.webmanifest"]).catch(()=>{})).then(()=>self.skipWaiting()));
});
self.addEventListener("activate",event=>{
  event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k!==SHELL_CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim()));
});
self.addEventListener("fetch",event=>{
  const url = new URL(event.request.url);
  if(event.request.method==="GET" && (url.pathname==="/icon.svg" || url.pathname==="/manifest.webmanifest")){
    event.respondWith(caches.match(event.request).then(cached=>cached||fetch(event.request)));
    return;
  }
  if(event.request.mode!=="navigate" || event.request.method!=="GET")return;
  event.respondWith(fetch(event.request).catch(()=>new Response("<!doctype html><html lang=en><meta name=viewport content='width=device-width,initial-scale=1'><title>VyapaarOS offline</title><main style='font-family:system-ui,sans-serif;max-width:28rem;margin:4rem auto;padding:1.5rem'><h1>You are offline</h1><p>Reconnect to open your private workspace. Queued expenses remain safely stored on this device.</p><a href='/workspace'>Try again</a></main></html>",{status:503,headers:{"Content-Type":"text/html;charset=utf-8","Cache-Control":"no-store"}})));
});`;
  return new Response(source,{headers:{"Content-Type":"application/javascript","Cache-Control":"no-cache","Service-Worker-Allowed":"/"}});
}
