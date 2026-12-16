const boundCalendarEditors = new WeakSet();

function initCalendarEditor() {
  document.querySelectorAll('[data-calendar-editor-toggle]').forEach(toggle => {
    if (boundCalendarEditors.has(toggle)) return;
    const panel = document.getElementById(toggle.getAttribute('aria-controls'));
    if (!panel) return;
    boundCalendarEditors.add(toggle);
    const label = toggle.querySelector('[data-calendar-editor-toggle-label]');
    toggle.addEventListener('click', () => {
      const expanded = toggle.getAttribute('aria-expanded') === 'true';
      panel.hidden = expanded;
      toggle.setAttribute('aria-expanded', String(!expanded));
      if (label) label.textContent = expanded ? 'Edit split' : 'Close split editor';
    });
  });
}

document.addEventListener('DOMContentLoaded', initCalendarEditor);
document.addEventListener('app:navigated', initCalendarEditor);

const boundCalendarForms = new WeakSet();

function initCalendarDrag() {
  const dropForm = document.getElementById('calendar-drop-form');
  if (!dropForm || boundCalendarForms.has(dropForm)) return;
  boundCalendarForms.add(dropForm);

  const dragType = 'application/x-gymtracker-calendar-move';
  const status = document.getElementById('calendar-move-status');
  const suppressClickUntil = new WeakMap();
  const setStatus = message => {
    if (status) status.textContent = message;
  };
  const isCalendarDrag = transfer => Array.from(transfer?.types || []).includes(dragType);
  const clearDropTargets = () => {
    document.querySelectorAll('.calendar-day.is-drop-target').forEach(day => {
      day.classList.remove('is-drop-target');
    });
  };
  const submitMove = (mode, position, targetDate) => {
    if (!targetDate) {
      setStatus('Workout unchanged. Select a calendar date.');
      return;
    }
    dropForm.elements.mode.value = mode;
    dropForm.elements.position.value = position || '';
    dropForm.elements.target_date.value = targetDate;
    setStatus('');
    try {
      dropForm.requestSubmit();
    } catch (error) {
      console.error('Unable to submit the calendar move.', error);
      setStatus('The workout could not be moved. Use its date menu to choose a date.');
    }
  };
  const readPayload = transfer => {
    if (!isCalendarDrag(transfer)) return null;
    try {
      const payload = JSON.parse(transfer.getData(dragType));
      if (!payload || !['all', 'one'].includes(payload.mode)) {
        setStatus('The workout move could not be read. Use its date menu to choose a date.');
        return null;
      }
      const position = payload.position == null ? '' : String(payload.position);
      if (payload.mode === 'one' && !/^\d+$/.test(position)) {
        setStatus('The workout move could not be read. Use its date menu to choose a date.');
        return null;
      }
      return {mode: payload.mode, position};
    } catch (error) {
      console.error('Unable to read the workout move data.', error);
      setStatus('The workout move could not be read. Use its date menu to choose a date.');
      return null;
    }
  };

  document.querySelectorAll('[data-calendar-drag]').forEach(card => {
    card.addEventListener('click', event => {
      if (Date.now() >= (suppressClickUntil.get(card) || 0)) return;
      event.preventDefault();
      event.stopPropagation();
      suppressClickUntil.delete(card);
    });
    card.addEventListener('dragstart', event => {
      if (!event.dataTransfer) {
        setStatus('Move unavailable. Use the date menu to choose a date.');
        return;
      }
      const payload = {
        mode: card.dataset.calendarDrag,
        position: card.dataset.position || '',
      };
      event.dataTransfer.setData(dragType, JSON.stringify(payload));
      event.dataTransfer.setData('text/plain', 'Move workout');
      event.dataTransfer.effectAllowed = 'move';
      setStatus('');
    });
    card.addEventListener('dragend', () => {
      clearDropTargets();
      suppressClickUntil.set(card, Date.now() + 500);
    });
    card.addEventListener('pointerdown', event => {
      if (event.pointerType === 'mouse' || event.button !== 0) return;
      const startX = event.clientX;
      const startY = event.clientY;
      const pointerId = event.pointerId;
      let dragging = false;
      const move = moveEvent => {
        if (moveEvent.pointerId !== pointerId) return;
        if (Math.hypot(moveEvent.clientX - startX, moveEvent.clientY - startY) < 8) return;
        dragging = true;
        suppressClickUntil.set(card, Date.now() + 500);
        moveEvent.preventDefault();
        clearDropTargets();
        const target = document.elementFromPoint(moveEvent.clientX, moveEvent.clientY)
          ?.closest('[data-calendar-day]');
        target?.classList.add('is-drop-target');
      };
      const finish = endEvent => {
        if (endEvent.pointerId !== pointerId) return;
        document.removeEventListener('pointermove', move);
        document.removeEventListener('pointerup', finish);
        document.removeEventListener('pointercancel', cancel);
        if (!dragging || endEvent.type === 'pointercancel') {
          clearDropTargets();
          return;
        }
        suppressClickUntil.set(card, Date.now() + 500);
        const target = document.elementFromPoint(endEvent.clientX, endEvent.clientY)
          ?.closest('[data-calendar-day]');
        clearDropTargets();
        if (target) submitMove(card.dataset.calendarDrag, card.dataset.position || '', target.dataset.date);
        else setStatus('Workout unchanged. Select a calendar date.');
      };
      const cancel = endEvent => finish(endEvent);
      document.addEventListener('pointermove', move, {passive: false});
      document.addEventListener('pointerup', finish);
      document.addEventListener('pointercancel', cancel);
    });
  });

  document.addEventListener('dragstart', event => {
    if (!event.target.closest('[data-calendar-drag]')) event.preventDefault();
  }, true);
  document.addEventListener('dragover', event => {
    if (!isCalendarDrag(event.dataTransfer)) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = 'move';
    clearDropTargets();
    const target = event.target.closest('[data-calendar-day]');
    target?.classList.add('is-drop-target');
  });
  document.addEventListener('dragleave', event => {
    const day = event.target.closest('[data-calendar-day]');
    if (day && !day.contains(event.relatedTarget)) day.classList.remove('is-drop-target');
  });
  document.addEventListener('drop', event => {
    if (!isCalendarDrag(event.dataTransfer)) return;
    event.preventDefault();
    clearDropTargets();
    const target = event.target.closest('[data-calendar-day]');
    if (!target) {
      setStatus('Workout unchanged. Select a calendar date.');
      return;
    }
    const payload = readPayload(event.dataTransfer);
    if (payload) submitMove(payload.mode, payload.position, target.dataset.date);
  });
}

document.addEventListener('DOMContentLoaded', initCalendarDrag);
document.addEventListener('app:navigated', initCalendarDrag);
