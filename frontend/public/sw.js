// Service Worker for Web Push.
//
// Handles two events:
//   push              — show the notification body from the server's payload
//   notificationclick — focus an existing tab if any, otherwise open the URL
//
// The PWA shell (vite-plugin-pwa) registers its own service worker for
// offline caching; we keep this file separate and explicitly register it from
// lib/push.ts so the two responsibilities don't fight.

self.addEventListener("push", (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch {
    data = { body: event.data ? event.data.text() : "오늘의 영어 5분, 함께 해요." };
  }
  const title = data.title || "오늘의 영어";
  const options = {
    body: data.body || "오늘의 영어 5분, 함께 해요.",
    badge: "/icon-badge.png",
    icon: "/icon-192.png",
    data: { url: data.url || "/" },
    // Avoid stacking — replace any previous reminder.
    tag: "tutor-daily-reminder",
    renotify: false,
  };
  event.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = (event.notification.data && event.notification.data.url) || "/";
  event.waitUntil((async () => {
    const clients = await self.clients.matchAll({ type: "window",
                                                  includeUncontrolled: true });
    for (const client of clients) {
      if (client.url.endsWith(url) && "focus" in client) return client.focus();
    }
    if (self.clients.openWindow) return self.clients.openWindow(url);
  })());
});
