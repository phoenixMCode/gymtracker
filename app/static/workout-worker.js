// No fetch handler or caches: private workout pages always come from the server.
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('notificationclick', event => {
  event.notification.close();
  const id = event.notification.data?.sessionId;
  if (!/^\d+$/.test(String(id))) return;
  const exercise = event.notification.data?.exerciseId;
  const query = /^\d+$/.test(String(exercise)) ? `&exercise_id=${exercise}` : '';
  const url = new URL(`/?session_id=${id}${query}#log-set`, self.location.origin).href;
  event.waitUntil((async () => {
    const windows = await self.clients.matchAll({type: 'window', includeUncontrolled: true});
    const existing = windows.find(client => client.url === url);
    if (existing) return existing.focus();
    return self.clients.openWindow(url);
  })());
});
