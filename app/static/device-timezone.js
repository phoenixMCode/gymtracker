(() => {
  let timezone;
  try {
    timezone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  } catch (_) {
    return;
  }
  if (!timezone) return;

  const current = document.cookie.split('; ').find(value => value.startsWith('device_timezone='))?.slice('device_timezone='.length);
  const encoded = encodeURIComponent(timezone);
  if (current === encoded) {
    try { sessionStorage.removeItem('device-timezone-pending'); } catch (_) {}
    return;
  }

  try {
    if (sessionStorage.getItem('device-timezone-pending') === timezone) return;
    sessionStorage.setItem('device-timezone-pending', timezone);
  } catch (_) {
    return;
  }
  document.cookie = `device_timezone=${encoded}; Path=/; Max-Age=31536000; SameSite=Lax${location.protocol === 'https:' ? '; Secure' : ''}`;
  location.reload();
})();
