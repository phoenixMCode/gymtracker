(() => {
  const boundEditors = new WeakSet();
  const boundProgramOrderForms = new WeakSet();

  function initSplitPatternEditors() {
    document.querySelectorAll('[data-split-pattern-editor]').forEach(form => {
      if (boundEditors.has(form)) return;
      boundEditors.add(form);
      const list = form.querySelector('[data-split-pattern-list]');
      const value = form.querySelector('[data-split-pattern-value]');
      const status = form.querySelector('[data-split-pattern-status]');
      if (!list || !value) return;

      const slots = () => Array.from(list.querySelectorAll('[data-split-slot]'));
      const refresh = () => {
        slots().forEach((slot, index) => {
          const number = slot.querySelector('.split-slot-index');
          if (number) number.textContent = String(index + 1);
          slot.setAttribute('aria-label', `Day ${index + 1}: ${slot.querySelector('.split-slot-copy > strong, :scope > strong')?.textContent || 'Rest day'}`);
        });
        value.value = slots().map(slot => slot.dataset.token).join(',');
      };
      const say = message => { if (status) status.textContent = message; };
      const insertRelative = (slot, target, after) => {
        if (!target || slot === target) return false;
        const before = new Map(slots().map(item => [item, item.getBoundingClientRect()]));
        if (after) list.insertBefore(slot, target.nextSibling);
        else list.insertBefore(slot, target);
        refresh();
        slots().forEach(item => {
          const previous = before.get(item);
          if (!previous) return;
          const current = item.getBoundingClientRect();
          const dx = previous.left - current.left;
          const dy = previous.top - current.top;
          if (!dx && !dy) return;
          item.style.transition = 'none';
          item.style.transform = `translate(${dx}px,${dy}px)`;
          item.classList.add('is-shifting');
          requestAnimationFrame(() => {
            item.style.transition = '';
            item.style.transform = '';
            window.setTimeout(() => item.classList.remove('is-shifting'), 260);
          });
        });
        return true;
      };

      let drag = null;
      const reorderAtPoint = (slot, point) => {
        const target = document.elementFromPoint(point.x, point.y)?.closest('[data-split-slot]');
        if (!target || !list.contains(target) || target === slot) return false;
        const rect = target.getBoundingClientRect();
        const vertical = list.dataset.splitAxis === 'vertical';
        return insertRelative(slot, target, vertical ? point.y > rect.top + rect.height / 2 : point.x > rect.left + rect.width / 2);
      };
      const autoScroll = point => {
        const rect = list.getBoundingClientRect();
        const edge = 58;
        if (point.y < edge) window.scrollBy(0, -Math.ceil(3 + (edge - point.y) * .18));
        else if (point.y > window.innerHeight - edge) window.scrollBy(0, Math.ceil(3 + (point.y - (window.innerHeight - edge)) * .18));
        if (list.dataset.splitAxis !== 'vertical' && point.x < rect.left + edge && list.scrollLeft > 0) list.scrollBy({left:-Math.ceil(3 + (rect.left + edge - point.x) * .2),behavior:'auto'});
        else if (list.dataset.splitAxis !== 'vertical' && point.x > rect.right - edge && list.scrollLeft < list.scrollWidth - list.clientWidth) list.scrollBy({left:Math.ceil(3 + (point.x - (rect.right - edge)) * .2),behavior:'auto'});
      };
      const pendingMove = (slot, point, event, state) => {
        const dx = point.x - state.startX;
        const dy = point.y - state.startY;
        if (!state.gesture) {
          const swipeAxis = list.dataset.splitOptionSwipe || 'vertical';
          state.gesture = swipeAxis === 'horizontal'
            ? (Math.abs(dx) > Math.abs(dy) ? 'options' : 'page')
            : (Math.abs(dy) > Math.abs(dx) ? (dy < 0 ? 'options' : 'page') : 'rail');
          state.gestureLastY = state.startY;
          state.gestureStartScroll = list.scrollLeft;
          state.gestureStartX = state.startX;
        }
        if (state.gesture === 'rail') list.scrollLeft = state.gestureStartScroll - dx;
        else if (state.gesture === 'options') {
          const swipeAxis = list.dataset.splitOptionSwipe || 'vertical';
          if (swipeAxis === 'horizontal') {
            if (dx < -24) slot.classList.add('is-options-open');
            if (dx > 24) slot.classList.remove('is-options-open');
          } else {
            if (dy < -24) slot.classList.add('is-options-open');
            if (dy > 24) slot.classList.remove('is-options-open');
          }
        } else {
          window.scrollBy(0, state.gestureLastY - point.y);
          state.gestureLastY = point.y;
        }
        if (event.cancelable) event.preventDefault();
        return true;
      };
      list.addEventListener('touchstart', event => {
        if (event.touches.length === 2) document.dispatchEvent(new Event('calendar:pinchstart'));
      }, {passive:true});
      window.GymPointerDrag?.bind(document, '[data-split-slot]', {
        ignore:'button,a,input,select,textarea,summary,[contenteditable="true"]',
        axis:list.dataset.splitAxis === 'vertical' ? 'vertical' : undefined,
        immediate:(_slot, event) => Boolean(event.target.closest('[data-split-grip]')),
        accept:(slot, event) => !saving && form.dataset.editing === 'true'
          && slot.closest('[data-split-pattern-editor]') === form
          && (list.dataset.splitAxis !== 'vertical' || event?.pointerType !== 'touch'
              || Boolean(event.target.closest('[data-split-grip]'))),
        onPendingMove:pendingMove,
        autoScroll,
        onStart:slot => {
          drag = {slot, originalOrder:slots(), moved:false};
        },
        onMove:(slot, point) => {
          if (drag?.slot === slot && reorderAtPoint(slot, point)) drag.moved = true;
        },
        onDrop:slot => {
          if (drag?.slot === slot && drag.moved) {
            refresh();
            say('Workout order updated. Select Save split to keep the new order.');
          }
          drag = null;
          slot.classList.remove('is-options-open');
        },
        onCancel:(slot, reason) => {
          if (reason !== 'scroll' && drag?.slot === slot) {
            drag.originalOrder.forEach(item => list.append(item));
            refresh();
            slot.classList.remove('is-options-open');
          }
          if (reason !== 'scroll') drag = null;
        },
      });
      const editButton = form.querySelector('[data-split-edit-toggle]');
      let uneditedOrder = [];
      const setEditing = editing => {
        form.dataset.editing = String(editing);
        form.classList.toggle('is-editing', editing);
        form.querySelectorAll('[data-edit-only]').forEach(control => { control.hidden = !editing; });
        if (editButton) editButton.hidden = editing;
      };
      form.addEventListener('click', event => {
        if (event.target.closest('[data-split-edit-toggle]')) {
          uneditedOrder = slots();
          setEditing(true);
          form.querySelector('[data-split-cancel]')?.focus();
          say('Drag the grip up or down to reorder. With a keyboard, use the arrow keys.');
          return;
        }
        if (saving || form.dataset.editing !== 'true') return;
        if (event.target.closest('[data-split-cancel]')) {
          list.replaceChildren(...uneditedOrder);
          uneditedOrder.forEach(slot => slot.classList.remove('is-options-open'));
          refresh();
          setEditing(false);
          editButton?.focus();
          return;
        }
        const remove = event.target.closest('[data-split-remove-rest]');
        if (remove) {
          remove.closest('[data-split-slot]')?.remove();
          refresh();
          say('Rest day removed. Select Save split to keep the new order.');
          return;
        }
        if (event.target.closest('[data-split-add-rest]')) {
          if (slots().length >= 28) {
            say('A cycle can contain up to 28 slots.');
            return;
          }
          const slot = document.createElement('li');
          slot.className = 'split-pattern-slot program-split-cycle-slot is-rest';
          slot.dataset.splitSlot = '';
          slot.dataset.token = 'rest';
          slot.setAttribute('tabindex', '0');
          slot.innerHTML = '<span class="split-slot-index"></span><div class="split-slot-copy"><strong>Rest day</strong><small>Recovery</small></div><span class="split-slot-grip" data-split-grip aria-hidden="true">⠿</span><div class="split-slot-options"><button class="split-slot-remove" type="button" data-split-remove-rest>Remove rest day</button></div>';
          list.append(slot);
          refresh();
          say('Rest day added. Drag it to the desired place, then select Save split.');
        }
      });
      let saving = false;
      form.addEventListener('submit', async event => {
        event.preventDefault();
        if (form.dataset.editing !== 'true' || saving) return;
        refresh();
        saving = true;
        const save = form.querySelector('[data-split-save]');
        const cancel = form.querySelector('[data-split-cancel]');
        if (save) save.disabled = true;
        if (cancel) cancel.disabled = true;
        say('Saving split…');
        let redirecting = false;
        try {
          const response = await fetch(form.action, {
            method:'POST', headers:{Accept:'application/json'}, body:new FormData(form),
          });
          if (response.redirected && new URL(response.url).pathname === '/login') {
            say('Your session expired. Sign in again in another tab, then retry saving.');
            return;
          }
          const result = await response.json().catch(() => ({}));
          if (!response.ok || !result.redirect) {
            const guidance = response.status === 403 ? 'Reload Program and try again.' : 'Your edits are still here. Try saving again.';
            say(typeof result.detail === 'string' && response.status === 422
              ? 'Split not saved. ' + result.detail
              : 'Split not saved. ' + guidance);
            return;
          }
          const destination = new URL(result.redirect, location.origin);
          if (destination.origin !== location.origin || !['/program','/calendar'].includes(destination.pathname)) {
            say('The split was saved. Reload Program to see it.');
            return;
          }
          redirecting = true;
          location.assign(destination.href);
        } catch {
          say('Could not confirm the save. Your edits are still here. Try again.');
        } finally {
          if (!redirecting) {
            saving = false;
            if (save) save.disabled = false;
            if (cancel) cancel.disabled = false;
          }
        }
      });
      list.addEventListener('keydown', event => {
        const slot = event.target.closest('[data-split-slot]');
        if (saving || !slot || form.dataset.editing !== 'true' || !['ArrowUp', 'ArrowDown'].includes(event.key)) return;
        const target = event.key === 'ArrowUp' ? slot.previousElementSibling : slot.nextElementSibling;
        if (!target) return;
        event.preventDefault();
        insertRelative(slot, target, event.key === 'ArrowDown');
        slot.focus();
        say('Workout order updated. Select Save split to keep the new order.');
      });

      refresh();
    });
  }

  function initProgramSplitOrder() {
    const form = document.querySelector('[data-program-split-order-form]');
    const list = document.querySelector('[data-program-split-days]');
    const value = form?.querySelector('[data-program-split-order-value]');
    const status = form?.querySelector('[data-program-split-order-status]');
    if (!form || !list || !value || boundProgramOrderForms.has(form)) return;
    boundProgramOrderForms.add(form);
    const items = () => Array.from(list.querySelectorAll(':scope > [data-program-split-day]'));
    const refresh = () => {
      const days = items();
      days.forEach((item, index) => {
        const number = item.querySelector('[data-program-split-order-number]');
        if (number) number.textContent = String(index + 1);
      });
      value.value = days.map(item => item.dataset.dayId).join(',');
    };
    const say = message => { if (status) status.textContent = message; };
    const insertAtPoint = (item, point) => {
      const target = document.elementFromPoint(point.x, point.y)?.closest('[data-program-split-day]');
      if (!target || !list.contains(target) || target === item) return false;
      const rect = target.getBoundingClientRect();
      const after = point.y > rect.top + rect.height / 2;
      list.insertBefore(item, after ? target.nextSibling : target);
      refresh();
      return true;
    };
    list.addEventListener('touchstart', event => {
      if (event.touches.length === 2) document.dispatchEvent(new Event('calendar:pinchstart'));
    }, {passive:true});
    window.GymPointerDrag?.bind(document, '[data-program-split-day] > summary', {
      ignore:'button,a,input,select,textarea,[contenteditable="true"]',
      onPendingMove:(_item, point, event, state) => {
        state.gestureLastY ??= state.startY;
        window.scrollBy(0, state.gestureLastY - point.y);
        state.gestureLastY = point.y;
        event.preventDefault();
        return true;
      },
      autoScroll:point => {
        const edge = 64;
        if (point.y < edge) window.scrollBy(0, -Math.ceil(3 + (edge - point.y) * .18));
        else if (point.y > window.innerHeight - edge) window.scrollBy(0, Math.ceil(3 + (point.y - (window.innerHeight - edge)) * .18));
      },
      onStart:(_summary, state) => { state.originalOrder = items(); state.moved = false; },
      onMove:(summary, point, _event, state) => { if (insertAtPoint(summary.parentElement, point)) state.moved = true; },
      onDrop:(_item, _point, _event, state) => {
        refresh();
        if (state.moved) say('Day order changed. Save day order to apply it.');
      },
      onCancel:(_item, reason, state) => {
        if (reason !== 'scroll' && state.dragging && state.originalOrder) {
          state.originalOrder.forEach(item => list.append(item));
          refresh();
          say('Reorder cancelled. Day order was restored.');
        }
      },
    });
    list.addEventListener('keydown', event => {
      const item = event.target.closest('[data-program-split-day]');
      const summary = event.target.closest('summary');
      if (!item || summary?.parentElement !== item || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || !['ArrowUp', 'ArrowDown'].includes(event.key)) return;
      const target = event.key === 'ArrowUp' ? item.previousElementSibling : item.nextElementSibling;
      if (!target) return;
      event.preventDefault();
      list.insertBefore(item, event.key === 'ArrowUp' ? target : target.nextSibling);
      refresh();
      item.querySelector('summary')?.focus();
      say('Day order changed. Save day order to apply it.');
    });
    form.addEventListener('submit', () => {
      refresh();
      window.dispatchEvent(new CustomEvent('app:loading-start'));
    });
    refresh();
  }

  document.addEventListener('DOMContentLoaded', initSplitPatternEditors);
  document.addEventListener('app:navigated', () => {
    initSplitPatternEditors();
    initProgramSplitOrder();
  });
  document.addEventListener('DOMContentLoaded', initProgramSplitOrder);
})();
