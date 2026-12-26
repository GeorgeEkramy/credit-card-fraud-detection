// Makes the site installable, keeps the public checks working with no connection, and receives shared messages.
// FILES is filled in by the build (vite.config.ts).
const FILES = __FILES__;
const CACHE = "sentinel";

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(CACHE)
      .then((cache) => cache.addAll(FILES))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.open(CACHE).then(async (cache) => {
      const old = (await cache.keys()).filter((request) => !FILES.includes(new URL(request.url).pathname));
      await Promise.all(old.map((request) => cache.delete(request)));
      await self.clients.claim();
    }),
  );
});

// "Share" from a phone's messages app. The text moves on in the part of the address that is never sent to a server.
async function shared(request) {
  const form = await request.formData();
  const text = ["title", "text", "url"].map((name) => form.get(name)).filter(Boolean).join(" ");
  return Response.redirect(`${location.origin}/message#text=${encodeURIComponent(text.slice(0, 5000))}`, 303);
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  const { origin, pathname } = new URL(request.url);
  if (origin !== location.origin) return;
  if (request.method === "POST" && pathname === "/share") return event.respondWith(shared(request));
  // Only the site's own files. What the API answers belongs to the signed-in person and is never kept.
  const built = pathname.startsWith("/assets/"); // the name changes whenever the content does
  if (request.method !== "GET" || (!built && request.mode !== "navigate" && !FILES.includes(pathname))) return;
  event.respondWith(
    built
      ? caches.match(pathname).then((kept) => kept ?? fetchAndKeep(request, pathname))
      : fetch(request).catch(async () => (await caches.match(pathname)) ?? caches.match("/")),
  );
});

async function fetchAndKeep(request, pathname) {
  const answer = await fetch(request);
  if (answer.ok) await (await caches.open(CACHE)).put(pathname, answer.clone());
  return answer;
}
