(() => {
  const boundEditors = new WeakSet();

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
          const up = slot.querySelector('[data-split-move="up"]');
          const down = slot.querySelector('[data-split-move="down"]');
          if (number) number.textContent = String(index + 1);
          if (up) up.disabled = index === 0;
          if (down) down.disabled = index === slots().length - 1;
        });
        value.value = slots().map(slot => slot.dataset.token).join(',');
      };
      const say = message => { if (status) status.textContent = message; };
      const insertRelative = (slot, target, after) => {
        if (!target || slot === target) return;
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
      };

      let drag = null;
      form.addEventListener('pointerdown', event => {
        if (event.button !== 0 || event.target.closest('[data-split-move],[data-split-remove-rest],[data-split-add-rest]')) return;
        const slot = event.target.closest('[data-split-slot]');
        if (!slot) return;
        drag = {slot, pointerId:event.pointerId, x:event.clientX, y:event.clientY, active:false, held:event.pointerType !== 'touch', timer:null};
        if (!drag.held) drag.timer = window.setTimeout(() => {
          if (drag?.slot === slot) {
            drag.held = true;
            slot.classList.add('is-holding');
          }
        }, 220);
      });
      document.addEventListener('pointermove', event => {
        if (!drag || event.pointerId !== drag.pointerId) return;
        if (!drag.active && !drag.held) {
          if (Math.hypot(event.clientX - drag.x, event.clientY - drag.y) > 8) {
            window.clearTimeout(drag.timer);
            drag = null;
          }
          return;
        }
        if (!drag.active && Math.hypot(event.clientX - drag.x, event.clientY - drag.y) < 6) return;
        drag.active = true;
        event.preventDefault();
        drag.slot.classList.remove('is-holding');
        drag.slot.classList.add('is-dragging');
        const edge = 64;
        if (event.clientY < edge) window.scrollBy(0, -Math.ceil(4 + (edge - event.clientY) * .18));
        else if (event.clientY > window.innerHeight - edge) window.scrollBy(0, Math.ceil(4 + (event.clientY - (window.innerHeight - edge)) * .18));
        const rect = list.getBoundingClientRect();
        if (event.clientX < rect.left + edge) list.scrollBy({left:-Math.ceil(4 + (rect.left + edge - event.clientX) * .18),behavior:'auto'});
        else if (event.clientX > rect.right - edge) list.scrollBy({left:Math.ceil(4 + (event.clientX - (rect.right - edge)) * .18),behavior:'auto'});
        const target = document.elementFromPoint(event.clientX, event.clientY)?.closest('[data-split-slot]');
        if (target && list.contains(target) && target !== drag.slot) {
          const rect = target.getBoundingClientRect();
          insertRelative(drag.slot, target, event.clientX > rect.left + rect.width / 2);
        }
      }, {passive:false});
      document.addEventListener('pointerup', event => {
        if (!drag || event.pointerId !== drag.pointerId) return;
        const moved = drag.active;
        window.clearTimeout(drag.timer);
        drag.slot.classList.remove('is-holding');
        drag.slot.classList.remove('is-dragging');
        drag = null;
        if (moved) {
          refresh();
          say('Workout order updated. Save split order to apply it.');
        }
      });
      document.addEventListener('pointercancel', event => {
        if (!drag || event.pointerId !== drag.pointerId) return;
        window.clearTimeout(drag.timer);
        drag.slot.classList.remove('is-holding');
        drag.slot.classList.remove('is-dragging');
        drag = null;
      });

      form.addEventListener('click', event => {
        const remove = event.target.closest('[data-split-remove-rest]');
        if (remove) {
          remove.closest('[data-split-slot]')?.remove();
          refresh();
          say('Rest day removed. Save split order to apply the change.');
          return;
        }
        const move = event.target.closest('[data-split-move]');
        if (move) {
          const slot = move.closest('[data-split-slot]');
          const sibling = move.dataset.splitMove === 'up' ? slot.previousElementSibling : slot.nextElementSibling;
          if (sibling) {
            if (move.dataset.splitMove === 'up') list.insertBefore(slot, sibling);
            else list.insertBefore(sibling, slot);
            refresh();
            say('Workout order updated. Save split order to apply it.');
          }
          return;
        }
        if (event.target.closest('[data-split-add-rest]')) {
          if (slots().length >= 28) {
            say('A cycle can contain up to 28 slots.');
            return;
          }
          const slot = document.createElement('li');
          slot.className = 'split-pattern-slot is-rest';
          slot.dataset.splitSlot = '';
          slot.dataset.token = 'rest';
          slot.innerHTML = '<button class="split-drag-handle" type="button" data-split-drag-handle aria-label="Drag or reorder Rest day" title="Drag to reorder">↕</button><span class="split-slot-index"></span><strong>Rest day</strong><small>Recovery</small><button class="split-slot-remove" type="button" data-split-remove-rest aria-label="Remove rest day">×</button><div class="split-slot-keyboard"><button type="button" data-split-move="up" aria-label="Move Rest day earlier">↑</button><button type="button" data-split-move="down" aria-label="Move Rest day later">↓</button></div>';
          list.append(slot);
          refresh();
          say('Rest day added. Drag it to the desired place and save split order.');
        }
      });
      form.addEventListener('submit', () => {
        refresh();
        window.dispatchEvent(new CustomEvent('app:loading-start'));
      });
      refresh();
    });
  }

  document.addEventListener('DOMContentLoaded', initSplitPatternEditors);
  document.addEventListener('app:navigated', initSplitPatternEditors);
})();
