(() => {
 const bound = new WeakSet();
 let queue = Promise.resolve();
 const sentThisPage = new Set();
 function init() {
  const panel = document.querySelector('.workout-notification');
  if (!panel || bound.has(panel)) return;
  bound.add(panel);
  const button = document.getElementById('workout-notification-toggle');
  const status = document.getElementById('workout-notification-status');
  const select = document.querySelector('[data-set-form] [name=exercise_id]');
  const account = window.workoutAccount || 'local';
  const key = account === 'local' ? 'workout-notifications-enabled' : `workout-notifications-enabled-${account}`;
  let enabled = false;
  let registration;
  const sentKey = account === 'local' ? `workout-notification-sent-${panel.dataset.sessionId}` : `workout-notification-sent-${account}-${panel.dataset.sessionId}`;
  try { enabled = localStorage.getItem(key) === 'true'; } catch (_) {}
  if (!window.isSecureContext || !('serviceWorker' in navigator) || !('Notification' in window)) {
    button.disabled = true;
    status.textContent = 'Notifications need HTTPS and a supported browser. On iPhone, open the installed Home Screen app.';
    return;
  }
  const paint = () => { button.textContent = enabled ? 'Turn off workout notification' : 'Enable workout notification'; };
  const worker = async () => {
    if (!registration) {
      registration = await navigator.serviceWorker.register('/static/workout-worker.js');
      const pending = registration.installing || registration.waiting;
      if (pending && pending.state !== 'activated') await new Promise((resolve, reject) => {
        const timer = setTimeout(() => reject(new Error('Worker activation timed out')), 10000);
        pending.addEventListener('statechange', () => {
          if (pending.state === 'activated') { clearTimeout(timer); resolve(); }
          if (pending.state === 'redundant') { clearTimeout(timer); reject(new Error('Worker unavailable')); }
        });
      });
    }
    return registration;
  };
  const close = async () => {
    const reg = await worker();
    for (const notification of await reg.getNotifications({tag: 'workout-active'})) notification.close();
  };
  const update = (force = false) => {
    const send = async () => {
      if (!panel.isConnected || !enabled || Notification.permission !== 'granted') return;
      const lift = document.querySelector('[data-current-exercise-name]')?.textContent.trim();
      if (!lift || !select?.value) return;
      const reg = await worker();
      if (!enabled || !panel.isConnected) return;
      const notifications = await reg.getNotifications({tag: 'workout-active'});
      const existing = notifications.find(item => String(item.data?.sessionId) === panel.dataset.sessionId);
      let sent = sentThisPage.has(sentKey);
      try { sent = sent || localStorage.getItem(sentKey) === 'true'; } catch (_) {}
      const remember = () => {
        sentThisPage.add(sentKey);
        try { localStorage.setItem(sentKey, 'true'); } catch (_) {}
      };
      if (existing) {
        // Adopt notifications created before this preference was introduced too.
        remember();
        if (String(existing.data?.exerciseId) === select.value) {
          status.textContent = 'Your workout notification is already available.';
          return;
        }
      } else if (sent && force !== true) {
        status.textContent = 'Already sent for this workout. It will not repeat after being opened or dismissed. Turn off and enable again to show it again.';
        return;
      }
      await reg.showNotification(panel.dataset.sessionName, {
        body: `Current lift: ${lift}\nTap to return to your workout`,
        icon: '/static/icon-192.png', tag: 'workout-active',
        renotify: false, silent: true, requireInteraction: true,
        data: {sessionId: panel.dataset.sessionId, exerciseId: select.value}
      });
      remember();
      status.textContent = 'Workout notification updated. Your phone controls lock-screen visibility.';
    };
    queue = queue.then(() => navigator.locks
      ? navigator.locks.request('workout-notification-update', send)
      : send()
    ).catch(() => { status.textContent = 'Could not show the notification. Check notification settings or try again.'; });
    return queue;
  };
  button.addEventListener('click', async () => {
    button.disabled = true;
    try {
      if (enabled) {
        enabled = false;
        await queue;
        await close();
        status.textContent = 'Workout notifications turned off.';
      } else {
        const permission = await Notification.requestPermission();
        if (permission !== 'granted') {
          status.textContent = 'Notifications were not enabled. You can allow them in your browser or phone settings.';
          return;
        }
        enabled = true;
        await update(true);
      }
    } catch (_) { status.textContent = 'Notifications are unavailable. Try opening the app from your Home Screen.'; }
    finally {
      try { localStorage.setItem(key, String(enabled)); } catch (_) {}
      paint(); button.disabled = false;
    }
  });
  document.addEventListener('workout:lift-changed', update);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) update(); });
  // Wait for the server to confirm completion; failed requests leave the shortcut intact.
  const completion = document.querySelector(`form[action="/sessions/${panel.dataset.sessionId}/complete"]`);
  document.addEventListener('submit', async event => {
    if (!panel.isConnected || event.target !== completion || event.defaultPrevented || !enabled) return;
    event.preventDefault();
    const submit = completion.querySelector('button');
    if (submit) submit.disabled = true;
    try {
      const response = await fetch(completion.action, {method: 'POST', body: new FormData(completion)});
      if (!response.ok || !response.redirected || new URL(response.url).pathname === '/login') throw new Error('Not completed');
      enabled = false;
      await queue;
      try { await close(); } catch (_) {}
      window.location.assign(response.url);
    } catch (_) {
      status.textContent = 'Could not confirm completion. Reload to check the workout before retrying.';
      if (submit) submit.disabled = false;
    }
  });
  enabled = enabled && Notification.permission === 'granted';
  paint();
  // Existing lift selection is restored by the page's DOMContentLoaded handler first.
  setTimeout(update, 0);
 }
 document.addEventListener('DOMContentLoaded', init);
 document.addEventListener('app:navigated', init);
})();
