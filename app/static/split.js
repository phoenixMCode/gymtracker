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
          if (number) number.textContent = String(index + 1);
          slot.setAttribute('aria-label', `Day ${index + 1}: ${slot.querySelector(':scope > strong')?.textContent || 'Rest day'}`);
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
      let edgeFrame = 0;
      function reorderAtPointer() {
        if (!drag?.active) return;
        const point = drag.point;
        const rect = list.getBoundingClientRect();
        const edge = 58;
        if (point.y < edge) window.scrollBy(0, -Math.ceil(3 + (edge - point.y) * .18));
        else if (point.y > window.innerHeight - edge) window.scrollBy(0, Math.ceil(3 + (point.y - (window.innerHeight - edge)) * .18));
        if (point.x < rect.left + edge && list.scrollLeft > 0) list.scrollBy({left:-Math.ceil(3 + (rect.left + edge - point.x) * .2),behavior:'auto'});
        else if (point.x > rect.right - edge && list.scrollLeft < list.scrollWidth - list.clientWidth) list.scrollBy({left:Math.ceil(3 + (point.x - (rect.right - edge)) * .2),behavior:'auto'});
        const target = document.elementFromPoint(point.x, point.y)?.closest('[data-split-slot]');
        if (target && list.contains(target) && target !== drag.slot) {
          const targetRect = target.getBoundingClientRect();
          insertRelative(drag.slot, target, point.x > targetRect.left + targetRect.width / 2);
        }
        edgeFrame = requestAnimationFrame(reorderAtPointer);
      }
      form.addEventListener('pointerdown', event => {
        if (event.button !== 0 || event.target.closest('button,a,input,select,textarea,[contenteditable="true"]')) return;
        const slot = event.target.closest('[data-split-slot]');
        if (!slot) return;
        drag = {slot, pointerId:event.pointerId, x:event.clientX, y:event.clientY, startX:event.clientX, startY:event.clientY, startScroll:list.scrollLeft, originalOrder:slots(), active:false, held:event.pointerType !== 'touch', gesture:'', timer:null, point:{x:event.clientX,y:event.clientY}};
        if (!drag.held) drag.timer = window.setTimeout(() => {
          if (drag?.slot === slot) {
            drag.held = true;
            slot.classList.add('is-holding');
          }
        }, 220);
      });
      document.addEventListener('pointermove', event => {
        if (!drag || event.pointerId !== drag.pointerId) return;
        drag.point = {x:event.clientX,y:event.clientY};
        if (!drag.held && !drag.gesture) {
          const dx = event.clientX - drag.startX;
          const dy = event.clientY - drag.startY;
          if (Math.hypot(dx, dy) < 10) return;
          window.clearTimeout(drag.timer);
          drag.gesture = Math.abs(dy) > Math.abs(dx) ? 'options' : 'scroll';
          drag.slot.classList.remove('is-holding');
          drag.slot.classList.toggle('is-options-open', drag.gesture === 'options' && dy < -24);
        }
        if (!drag.held) {
          if (drag.gesture === 'scroll') {
            event.preventDefault();
            list.scrollLeft = drag.startScroll - (event.clientX - drag.startX);
          } else if (drag.gesture === 'options') {
            event.preventDefault();
            if (event.clientY < drag.startY - 24) drag.slot.classList.add('is-options-open');
            if (event.clientY > drag.startY + 24) drag.slot.classList.remove('is-options-open');
          }
          return;
        }
        if (!drag.active && Math.hypot(event.clientX - drag.startX, event.clientY - drag.startY) < 6) return;
        drag.active = true;
        event.preventDefault();
        drag.slot.classList.remove('is-holding');
        drag.slot.classList.add('is-dragging');
        if (!edgeFrame) edgeFrame = requestAnimationFrame(reorderAtPointer);
      }, {passive:false});
      document.addEventListener('pointerup', event => {
        if (!drag || event.pointerId !== drag.pointerId) return;
        const moved = drag.active;
        window.clearTimeout(drag.timer);
        if (edgeFrame) cancelAnimationFrame(edgeFrame);
        edgeFrame = 0;
        drag.slot.classList.remove('is-holding');
        drag.slot.classList.remove('is-dragging');
        if (moved) drag.slot.classList.remove('is-options-open');
        drag = null;
        if (moved) {
          refresh();
          say('Workout order updated. Save split order to apply it.');
        }
      });
      document.addEventListener('pointercancel', event => {
        if (!drag || event.pointerId !== drag.pointerId) return;
        window.clearTimeout(drag.timer);
        if (edgeFrame) cancelAnimationFrame(edgeFrame);
        edgeFrame = 0;
        drag.slot.classList.remove('is-holding');
        drag.slot.classList.remove('is-dragging');
        drag.slot.classList.remove('is-options-open');
        drag.originalOrder.forEach(slot => list.append(slot));
        refresh();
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
        if (event.target.closest('[data-split-add-rest]')) {
          if (slots().length >= 28) {
            say('A cycle can contain up to 28 slots.');
            return;
          }
          const slot = document.createElement('li');
          slot.className = 'split-pattern-slot is-rest';
          slot.dataset.splitSlot = '';
          slot.dataset.token = 'rest';
          slot.setAttribute('tabindex', '0');
          slot.innerHTML = '<span class="split-slot-index"></span><strong>Rest day</strong><small>Recovery</small><div class="split-slot-options"><button class="split-slot-remove" type="button" data-split-remove-rest>Remove rest day</button></div>';
          list.append(slot);
          refresh();
          say('Rest day added. Drag it to the desired place and save split order.');
        }
      });
      list.addEventListener('keydown', event => {
        const slot = event.target.closest('[data-split-slot]');
        if (!slot || !['ArrowLeft', 'ArrowRight'].includes(event.key)) return;
        const target = event.key === 'ArrowLeft' ? slot.previousElementSibling : slot.nextElementSibling;
        if (!target) return;
        event.preventDefault();
        insertRelative(slot, target, event.key === 'ArrowRight');
        slot.focus();
        say('Workout order updated. Save split order to apply it.');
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
