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
      if (label) label.textContent = expanded ? 'Manage exercises' : 'Close exercise editor';
    });
  });
}

document.addEventListener('DOMContentLoaded', initCalendarEditor);
document.addEventListener('app:navigated', initCalendarEditor);

const boundCalendarForms = new WeakSet();
const boundCalendarCards = new WeakSet();
const boundCalendarRails = new WeakSet();

function initCalendarDrag() {
  document.querySelectorAll('#calendar-week').forEach(grid => {
    if (boundCalendarRails.has(grid)) return;
    boundCalendarRails.add(grid);
    grid.addEventListener('touchstart', event => {
      if (event.touches.length === 2) document.dispatchEvent(new Event('calendar:pinchstart'));
    }, {passive:true});
  });
  if (!document.getElementById('calendar-drop-form')) return;

  const dragType = 'application/x-gymtracker-calendar-move';
  const suppressClickUntil = new WeakMap();
  let activePointerDrag = null;
  const setStatus = message => {
    const status = document.getElementById('calendar-move-status');
    if (status) status.textContent = message;
  };
  const isCalendarDrag = transfer => Array.from(transfer?.types || []).includes(dragType);
  const clearDropTargets = () => {
    document.querySelectorAll('.calendar-day.is-drop-target').forEach(day => {
      day.classList.remove('is-drop-target');
    });
  };
  const autoScrollWhileDragging = (x, y) => {
    const rail = document.getElementById('calendar-week');
    if (rail) {
      const rect = rail.getBoundingClientRect();
      const edge = Math.min(72, rect.width * .22);
      if (x < rect.left + edge && rail.scrollLeft > 0) {
        rail.scrollLeft -= Math.ceil(2 + (rect.left + edge - x) * .045);
      } else if (x > rect.right - edge && rail.scrollLeft < rail.scrollWidth - rail.clientWidth) {
        rail.scrollLeft += Math.ceil(2 + (x - (rect.right - edge)) * .045);
      }
    }
    const verticalEdge = 64;
    if (y < verticalEdge) window.scrollBy(0, -Math.ceil(4 + (verticalEdge - y) * .18));
    else if (y > window.innerHeight - verticalEdge) {
      window.scrollBy(0, Math.ceil(4 + (y - (window.innerHeight - verticalEdge)) * .18));
    }
  };
  const markPointerDropTarget = (x, y) => {
    clearDropTargets();
    document.elementFromPoint(x, y)?.closest('[data-calendar-day]')?.classList.add('is-drop-target');
  };
  const submitMove = async (mode, position, targetDate, originDate = '') => {
    if (!targetDate) {
      setStatus('Workout unchanged. Select a calendar date.');
      return;
    }
    const dropForm = document.getElementById('calendar-drop-form');
    if (!dropForm) return;
    const originalDate = originDate || activePointerDrag?.originDate || dropForm.elements.target_date.value;
    if (targetDate === originalDate) { setStatus(''); return; }
    const today = document.querySelector('.calendar-day.is-today')?.dataset.date;
    const moveToToday = mode === 'one' && targetDate === today;
    dropForm.elements.mode.value = moveToToday ? 'one_skip_prior' : mode;
    window.dispatchEvent(new CustomEvent('app:loading-start'));
    dropForm.elements.position.value = position || '';
    dropForm.elements.target_date.value = targetDate;
    setStatus('');
    try {
      const response = await fetch(dropForm.action, {
        method: 'POST', body: new FormData(dropForm), credentials: 'same-origin', cache: 'no-store',
        headers: {'X-App-Calendar-Move': '1', 'X-App-Navigation': '1'},
      });
      if (!response.ok || new URL(response.url, location.origin).pathname === '/login') {
        if (new URL(response.url, location.origin).pathname === '/login') location.assign('/login');
        throw new Error(`Calendar move failed: ${response.status}`);
      }
      const html = await response.text();
      const parsed = new DOMParser().parseFromString(html, 'text/html');
      const nextWeek = parsed.getElementById('calendar-week');
      const nextControls = parsed.querySelector('.calendar-controls');
      const currentWeek = document.getElementById('calendar-week');
      const currentControls = document.querySelector('.calendar-controls');
      if (!nextWeek || !currentWeek) throw new Error('Updated calendar was not returned');
      nextWeek.scrollLeft = currentWeek.scrollLeft;
      currentWeek.replaceWith(document.importNode(nextWeek, true));
      if (nextControls && currentControls) currentControls.replaceWith(document.importNode(nextControls, true));
      setStatus(moveToToday
        ? 'Workout moved to today. Your split continues from here.'
        : 'Workout moved. Your week is up to date.');
      document.dispatchEvent(new CustomEvent('app:calendar-moved'));
      document.dispatchEvent(new CustomEvent('app:navigated'));
    } catch (error) {
      console.error('Unable to submit the calendar move.', error);
      setStatus('The workout could not be moved. Use its date menu to choose a date.');
    } finally {
      window.dispatchEvent(new CustomEvent('app:loading-end'));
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
      return {mode: payload.mode, position, originDate: payload.originDate || ''};
    } catch (error) {
      console.error('Unable to read the workout move data.', error);
      setStatus('The workout move could not be read. Use its date menu to choose a date.');
      return null;
    }
  };

  document.querySelectorAll('[data-calendar-drag]').forEach(card => {
    if (boundCalendarCards.has(card)) return;
    boundCalendarCards.add(card);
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
        originDate: card.dataset.originDate || '',
        mode: card.dataset.calendarDrag,
        position: card.dataset.position || '',
      };
      event.dataTransfer.setData(dragType, JSON.stringify(payload));
      event.dataTransfer.setData('text/plain', 'Move workout');
      event.dataTransfer.effectAllowed = 'move';
      const bounds = card.getBoundingClientRect();
      event.dataTransfer.setDragImage(card, bounds.width / 2, bounds.height / 2);
      card.classList.add('is-dragging');
      document.getElementById('calendar-week')?.classList.add('is-calendar-dragging');
      setStatus('');
    });
    card.addEventListener('dragend', () => {
      clearDropTargets();
      card.classList.remove('is-dragging');
      document.getElementById('calendar-week')?.classList.remove('is-calendar-dragging');
      suppressClickUntil.set(card, Date.now() + 500);
    });
  });

  window.GymPointerDrag?.bind(document, '[data-calendar-drag]', {
    accept:(_card, event) => event.pointerType === 'touch',
    autoScroll: point => autoScrollWhileDragging(point.x, point.y),
    onStart: card => {
      activePointerDrag = {originDate:card.dataset.originDate || ''};
      document.getElementById('calendar-week')?.classList.add('is-calendar-dragging');
      setStatus('');
    },
    onMove: (_card, point) => {
      markPointerDropTarget(point.x, point.y);
    },
    onDrop: (card, point) => {
      const target = document.elementFromPoint(point.x, point.y)?.closest('[data-calendar-day]');
      clearDropTargets();
      document.getElementById('calendar-week')?.classList.remove('is-calendar-dragging');
      activePointerDrag = null;
      if (target) submitMove(card.dataset.calendarDrag, card.dataset.position || '', target.dataset.date, card.dataset.originDate || '');
      else setStatus('Workout unchanged. Select a calendar date.');
    },
    onCancel: () => {
      clearDropTargets();
      document.getElementById('calendar-week')?.classList.remove('is-calendar-dragging');
      activePointerDrag = null;
    },
  });
  if (boundCalendarForms.has(document)) return;
  boundCalendarForms.add(document);
  document.addEventListener('dragstart', event => {
    if (!event.target.closest('[data-calendar-drag]')) event.preventDefault();
  }, true);
  // Native desktop drags can start several screens away from Today.
  let scrollFrame = 0;
  let dragPoint = null;
  const scrollToDropTarget = () => {
    autoScrollWhileDragging(dragPoint.x, dragPoint.y);
    markPointerDropTarget(dragPoint.x, dragPoint.y);
    scrollFrame = window.requestAnimationFrame(scrollToDropTarget);
  };
  const stopScrolling = () => {
    window.cancelAnimationFrame(scrollFrame);
    scrollFrame = 0;
  };
  document.addEventListener('dragend', stopScrolling);
  document.addEventListener('dragover', event => {
    if (!isCalendarDrag(event.dataTransfer)) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = 'move';
    dragPoint = {x:event.clientX, y:event.clientY};
    if (!scrollFrame) scrollToDropTarget();
  });
  document.addEventListener('dragleave', event => {
    if (!event.relatedTarget) stopScrolling();
    const day = event.target.closest('[data-calendar-day]');
    if (day && !day.contains(event.relatedTarget)) day.classList.remove('is-drop-target');
  });
  document.addEventListener('drop', event => {
    stopScrolling();
    if (!isCalendarDrag(event.dataTransfer)) return;
    event.preventDefault();
    clearDropTargets();
    const target = event.target.closest('[data-calendar-day]');
    if (!target) {
      setStatus('Workout unchanged. Select a calendar date.');
      return;
    }
    const payload = readPayload(event.dataTransfer);
    if (payload) submitMove(payload.mode, payload.position, target.dataset.date, payload.originDate);
  });
}

document.addEventListener('DOMContentLoaded', initCalendarDrag);
document.addEventListener('app:navigated', initCalendarDrag);
