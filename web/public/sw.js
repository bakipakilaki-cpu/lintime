// Shows "your child asks for more time". The message itself is empty, so the phone's push service learns nothing about the child.
const l = new URL(self.location).searchParams.get('l');
const body = { sr: 'Dete traži još vremena. Dodirni da odgovoriš.', ru: 'Ребёнок просит ещё время. Нажмите, чтобы ответить.' }[l] || 'Your child asks for more time. Tap to answer.';
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()));
self.addEventListener('push', (e) => e.waitUntil(self.registration.showNotification('LinTime', { body, icon: '/icon-192.png', tag: 'time', renotify: true })));
self.addEventListener('notificationclick', (e) => {
  e.notification.close();
  e.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(async (all) => {
    const open = all.find((c) => new URL(c.url).pathname.startsWith('/panel'));
    if (!open) return self.clients.openWindow('/panel?tab=requests');
    open.postMessage('requests'); return open.focus();
  }));
});
