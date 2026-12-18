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

const boundCalendarZoomRails = new WeakSet();
const boundCalendarZoomButtons = new WeakSet();
const CALENDAR_ZOOM_KEY = 'gymtracker.calendarDayScale';
const MIN_CALENDAR_SCALE = 0.65;
const MAX_CALENDAR_SCALE = 1.4;

function savedCalendarScale() {
  try {
    const value = Number(localStorage.getItem(CALENDAR_ZOOM_KEY));
    return Number.isFinite(value) ? Math.min(MAX_CALENDAR_SCALE, Math.max(MIN_CALENDAR_SCALE, value)) : 1;
  } catch {
    return 1;
  }
}

function setCalendarScale(grid, scale, baseWidths, persist = true) {
  const bounded = Math.min(MAX_CALENDAR_SCALE, Math.max(MIN_CALENDAR_SCALE, scale));
  grid.style.setProperty('--calendar-day-width', `${Math.round(baseWidths.day * bounded)}px`);
  grid.style.setProperty('--calendar-today-width', `${Math.round(baseWidths.today * bounded)}px`);
  grid.dataset.calendarScale = String(bounded);
  const label = document.querySelector('[data-calendar-zoom-label]');
  if (label) label.textContent = `${Math.round(bounded * 100)}%`;
  if (persist) {
    try { localStorage.setItem(CALENDAR_ZOOM_KEY, String(bounded)); } catch { /* Zoom remains usable for this page. */ }
  }
}

function initCalendarZoom() {
  document.querySelectorAll('#calendar-week').forEach(grid => {
    if (boundCalendarZoomRails.has(grid)) return;
    const regularDay = grid.querySelector('.calendar-day:not(.is-today)') || grid.querySelector('.calendar-day');
    const todayDay = grid.querySelector('.calendar-day.is-today') || regularDay;
    if (!regularDay || !todayDay) return;
    boundCalendarZoomRails.add(grid);
    const computedWidth = element => Number.parseFloat(getComputedStyle(element).flexBasis) || element.getBoundingClientRect().width;
    const oldDayWidth = grid.style.getPropertyValue('--calendar-day-width');
    const oldTodayWidth = grid.style.getPropertyValue('--calendar-today-width');
    grid.style.removeProperty('--calendar-day-width');
    grid.style.removeProperty('--calendar-today-width');
    const baseWidths = {day:computedWidth(regularDay), today:computedWidth(todayDay)};
    if (oldDayWidth) grid.style.setProperty('--calendar-day-width', oldDayWidth);
    if (oldTodayWidth) grid.style.setProperty('--calendar-today-width', oldTodayWidth);
    const scale = savedCalendarScale();
    setCalendarScale(grid, scale, baseWidths);

    let pinchStart = null;
    grid.addEventListener('touchstart', event => {
      if (event.touches.length !== 2) return;
      document.dispatchEvent(new Event('calendar:pinchstart'));
      const [first, second] = event.touches;
      pinchStart = {
        distance:Math.hypot(first.clientX - second.clientX, first.clientY - second.clientY),
        scale:Number(grid.dataset.calendarScale) || 1,
      };
    }, {passive:true});
    grid.addEventListener('touchmove', event => {
      if (!pinchStart || event.touches.length !== 2) return;
      event.preventDefault();
      const [first, second] = event.touches;
      const distance = Math.hypot(first.clientX - second.clientX, first.clientY - second.clientY);
      setCalendarScale(grid, pinchStart.scale * distance / Math.max(1, pinchStart.distance), baseWidths, false);
    }, {passive:false});
    const endPinch = event => {
      if (event.touches.length >= 2 || !pinchStart) return;
      try { localStorage.setItem(CALENDAR_ZOOM_KEY, grid.dataset.calendarScale || '1'); } catch { /* Keep the current size for this page. */ }
      pinchStart = null;
    };
    grid.addEventListener('touchend', endPinch, {passive:true});
    grid.addEventListener('touchcancel', endPinch, {passive:true});
  });

  document.querySelectorAll('[data-calendar-zoom]').forEach(button => {
    if (boundCalendarZoomButtons.has(button)) return;
    boundCalendarZoomButtons.add(button);
    button.addEventListener('click', () => {
      const grid = document.getElementById(button.getAttribute('aria-controls'));
      if (!grid) return;
      const regularDay = grid.querySelector('.calendar-day:not(.is-today)') || grid.querySelector('.calendar-day');
      const todayDay = grid.querySelector('.calendar-day.is-today') || regularDay;
      if (!regularDay || !todayDay) return;
      const oldDayWidth = grid.style.getPropertyValue('--calendar-day-width');
      const oldTodayWidth = grid.style.getPropertyValue('--calendar-today-width');
      grid.style.removeProperty('--calendar-day-width');
      grid.style.removeProperty('--calendar-today-width');
      const baseWidths = {
        day:(Number.parseFloat(getComputedStyle(regularDay).flexBasis) || regularDay.getBoundingClientRect().width),
        today:(Number.parseFloat(getComputedStyle(todayDay).flexBasis) || todayDay.getBoundingClientRect().width),
      };
      if (oldDayWidth) grid.style.setProperty('--calendar-day-width', oldDayWidth);
      if (oldTodayWidth) grid.style.setProperty('--calendar-today-width', oldTodayWidth);
      const current = Number(grid.dataset.calendarScale) || 1;
      setCalendarScale(grid, current + (button.dataset.calendarZoom === 'in' ? .1 : -.1), baseWidths);
    });
  });
}

document.addEventListener('DOMContentLoaded', initCalendarZoom);
document.addEventListener('app:navigated', initCalendarZoom);

const boundCalendarForms = new WeakSet();
const boundCalendarCards = new WeakSet();

function initCalendarDrag() {
  const dropForm = document.getElementById('calendar-drop-form');
  if (!dropForm) return;

  const dragType = 'application/x-gymtracker-calendar-move';
  const status = document.getElementById('calendar-move-status');
  const suppressClickUntil = new WeakMap();
  const nativeOrigins = new WeakMap();
  let activePointerDrag = null;
  let pointerAutoScrollFrame = 0;
  let pointerPosition = null;
  const setStatus = message => {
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
  const stopPointerAutoScroll = () => {
    pointerPosition = null;
    if (pointerAutoScrollFrame) window.cancelAnimationFrame(pointerAutoScrollFrame);
    pointerAutoScrollFrame = 0;
  };
  const continuePointerAutoScroll = () => {
    if (pointerAutoScrollFrame || !pointerPosition) return;
    const tick = () => {
      pointerAutoScrollFrame = 0;
      if (!activePointerDrag || !pointerPosition) return;
      autoScrollWhileDragging(pointerPosition.x, pointerPosition.y);
      markPointerDropTarget(pointerPosition.x, pointerPosition.y);
      pointerAutoScrollFrame = window.requestAnimationFrame(tick);
    };
    pointerAutoScrollFrame = window.requestAnimationFrame(tick);
  };
  const submitMove = async (mode, position, targetDate, originDate = '') => {
    if (!targetDate) {
      setStatus('Workout unchanged. Select a calendar date.');
      return;
    }
    const originalDate = originDate || activePointerDrag?.originDate || dropForm.elements.target_date.value;
    if (targetDate === originalDate) { setStatus(''); return; }
    dropForm.elements.mode.value = mode;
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
      setStatus('Workout moved. Your week is up to date.');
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
      setStatus('');
    });
    card.addEventListener('dragend', () => {
      clearDropTargets();
      suppressClickUntil.set(card, Date.now() + 500);
    });
    card.addEventListener('pointerdown', event => {
      if (event.button !== 0) return;
      const startX = event.clientX;
      const startY = event.clientY;
      const originDate = card.dataset.originDate || '';
      const originRect = card.getBoundingClientRect();
      let ghost;
      const pointerId = event.pointerId;
      let dragging = false;
      let pinchCancelled = false;
      const cancelForPinch = () => {
        pinchCancelled = true;
        ghost?.remove();
        ghost = null;
      };
      document.addEventListener('calendar:pinchstart', cancelForPinch);
      const move = moveEvent => {
        if (moveEvent.pointerId !== pointerId) return;
        if (Math.hypot(moveEvent.clientX - startX, moveEvent.clientY - startY) < 8) return;
        dragging = true;
        if (!ghost) {
          ghost = card.cloneNode(true);
          ghost.classList.add('calendar-drag-ghost');
          ghost.style.width = `${originRect.width}px`;
          ghost.style.height = `${originRect.height}px`;
          ghost.style.left = '0';
          ghost.style.top = '0';
          ghost.removeAttribute('draggable');
          document.body.append(ghost);
          activePointerDrag = {originDate};
        }
        ghost.style.transform = `translate3d(${moveEvent.clientX + 12}px, ${moveEvent.clientY + 12}px, 0)`;
        suppressClickUntil.set(card, Date.now() + 500);
        moveEvent.preventDefault();
        pointerPosition = {x:moveEvent.clientX, y:moveEvent.clientY};
        continuePointerAutoScroll();
        markPointerDropTarget(moveEvent.clientX, moveEvent.clientY);
      };
      const finish = endEvent => {
        if (endEvent.pointerId !== pointerId) return;
        stopPointerAutoScroll();
        document.removeEventListener('pointermove', move);
        document.removeEventListener('pointerup', finish);
        document.removeEventListener('pointercancel', cancel);
        document.removeEventListener('calendar:pinchstart', cancelForPinch);
        if (!dragging || pinchCancelled || endEvent.type === 'pointercancel') {
          clearDropTargets();
          ghost?.remove();
          activePointerDrag = null;
          return;
        }
        suppressClickUntil.set(card, Date.now() + 500);
        const ghostTarget = document.elementFromPoint(endEvent.clientX, endEvent.clientY)
          ?.closest('[data-calendar-day]');
        const target = ghostTarget;
        clearDropTargets();
        ghost?.remove();
        activePointerDrag = null;
        if (target) submitMove(card.dataset.calendarDrag, card.dataset.position || '', target.dataset.date, originDate);
        else setStatus('Workout unchanged. Select a calendar date.');
      };
      const cancel = endEvent => finish(endEvent);
      document.addEventListener('pointermove', move, {passive: false});
      document.addEventListener('pointerup', finish);
      document.addEventListener('pointercancel', cancel);
    });
  });

  if (boundCalendarForms.has(document)) return;
  boundCalendarForms.add(document);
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
    if (payload) submitMove(payload.mode, payload.position, target.dataset.date, payload.originDate);
  });
}

document.addEventListener('DOMContentLoaded', initCalendarDrag);
document.addEventListener('app:navigated', initCalendarDrag);
