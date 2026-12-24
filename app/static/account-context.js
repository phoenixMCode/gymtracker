// Account changes invalidate all retained documents, including other open tabs.
(() => {
  const account = document.querySelector('meta[name="account-id"]')?.content || '';
  window.workoutAccount = account;
  if (account === 'local') return;
  const marker = 'gym-active-account';
  const leave = () => {
    document.documentElement.style.visibility = 'hidden';
    location.replace('/login');
  };
  try {
    if (localStorage.getItem(marker) !== account) {
      // Discard old unscoped drafts and notification preferences on account change.
      for (const key of Object.keys(localStorage)) {
        if (key.startsWith('workout-')) localStorage.removeItem(key);
      }
      for (const key of Object.keys(sessionStorage)) {
        if (key.startsWith('workout-')) sessionStorage.removeItem(key);
      }
      localStorage.setItem(marker, account);
      if ('serviceWorker' in navigator) navigator.serviceWorker.getRegistrations()
        .then(registrations => Promise.all(registrations.map(async registration => {
          for (const notification of await registration.getNotifications()) notification.close();
        }))).catch(() => {});
    }
  } catch (_) { /* Private browsing may disable storage. */ }
  window.addEventListener('storage', event => {
    if (event.key === marker && event.newValue !== account) leave();
  });
  window.addEventListener('pagehide', () => { document.documentElement.style.visibility = 'hidden'; });
  window.addEventListener('pageshow', event => {
    if (event.persisted) leave();
    else document.documentElement.style.visibility = '';
  });
  const originalFetch = window.fetch.bind(window);
  window.fetch = async (...args) => {
    const response = await originalFetch(...args);
    const identity = response.headers.get('X-Account-ID');
    if ((identity && identity !== account) ||
        (account && new URL(response.url, location.origin).pathname === '/login')) {
      leave();
      throw new Error('Account changed; reloading');
    }
    return response;
  };
})();
