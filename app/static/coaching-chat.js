(() => {
  const boundForms = new WeakSet();
  const boundRefreshStates = new WeakSet();

  function initCoachChat() {
    const log = document.querySelector('.chat-log');
    log?.lastElementChild?.scrollIntoView({block:'start'});
    document.querySelectorAll('.chat-form').forEach(form => {
      if (boundForms.has(form)) return;
      boundForms.add(form);
      form.addEventListener('submit', () => {
        const button = form.querySelector('button[type="submit"]');
        if (button) {
          button.disabled = true;
          button.textContent = 'Coach is thinking…';
        }
      });
    });
    document.querySelectorAll('[data-coach-refresh]').forEach(state => {
      if (boundRefreshStates.has(state)) return;
      boundRefreshStates.add(state);
      window.setTimeout(() => {
        const message = document.querySelector('.chat-form textarea');
        if (!message?.matches(':focus') && !message?.value) location.reload();
      }, 5000);
    });
  }

  document.addEventListener('DOMContentLoaded', initCoachChat);
  document.addEventListener('app:navigated', initCoachChat);
})();
