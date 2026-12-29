(() => {
  function init() {
    const form = document.querySelector('[data-saved-editor]');
    if (!form || form.dataset.bound) return;
    form.dataset.bound = 'true';
    const data = JSON.parse(form.querySelector('[data-saved-data]').textContent);
    const list = form.querySelector('[data-saved-slots]');
    const value = form.querySelector('[data-saved-value]');
    const status = form.querySelector('[data-saved-status]');
    let slots = data.slots;
    const openExercises = new WeakSet();
    const say = s => { status.textContent = s; };
    const element = (tag, text, cls) => {
      const el = document.createElement(tag);
      if (text) el.textContent = text;
      if (cls) el.className = cls;
      return el;
    };
    const button = (label, fn) => {
      const el = element('button', label, 'secondary');
      el.type = 'button';
      el.addEventListener('click', fn);
      return el;
    };
    const sync = () => { value.value = JSON.stringify(slots); };
    function move(from, to) {
      if (to < 0 || to >= slots.length || from === to) return;
      slots.splice(to, 0, slots.splice(from, 1)[0]);
      render();
      say('Order changed. Save to keep it.');
    }
    function render() {
      list.replaceChildren();
      slots.forEach((slot, index) => {
        const card = element('section', '', 'saved-slot');
        const head = element('div', '', 'saved-title');
        const grip = element('span', '⠿', 'saved-grip');
        grip.dataset.savedGrip = '';
        grip.setAttribute('aria-hidden', 'true');
        head.append(grip, element('strong', 'Day ' + (index + 1) + (slot.rest ? ' · Rest' : ' · Workout')));
        card.append(head);
        card.dataset.slotIndex = String(index);
        card.dataset.originalIndex = String(index);
        if (!slot.rest) {
          const label = element('label', 'Workout name');
          const input = element('input');
          input.required = true; input.maxLength = 120; input.value = slot.name || '';
          input.addEventListener('input', () => { slot.name = input.value; sync(); });
          label.append(input); card.append(label);
          const items = element('div');
          slot.items.forEach((item, n) => {
            const row = element('div', '', 'saved-title');
            const name = data.exercises.find(e => e.id === item.exercise_id)?.display_name || 'Exercise';
            row.append(element('span', name), button('Remove', () => { openExercises.add(slot); slot.items.splice(n, 1); render(); }));
            items.append(row);
            const details = element('details');
            details.append(element('summary', 'Targets and order'));
            const targets = item.targets || (item.targets = {});
            [['target_sets','Sets'],['target_reps_min','Min reps'],['target_reps_max','Max reps']].forEach(([key, title]) => {
              const label = element('label', title);
              const input = element('input');
              input.type = 'number'; input.min = '1'; input.max = '1000';
              input.value = targets[key] ?? '';
              input.addEventListener('input', () => { targets[key] = input.value === '' ? null : Number(input.value); sync(); });
              label.append(input); details.append(label);
            });
            if (item.fixed_sets != null) {
              const label = element('label', 'Approve changing fixed sets ');
              const check = element('input'); check.type = 'checkbox'; check.checked = !!item.approve_fixed_change;
              check.onchange = () => { item.approve_fixed_change = check.checked; sync(); };
              label.append(check); details.append(label);
            }
            details.append(button('Move up', () => {
              if (n > 0) { [slot.items[n-1], slot.items[n]] = [slot.items[n], slot.items[n-1]]; render(); }
            }), button('Move down', () => {
              if (n+1 < slot.items.length) { [slot.items[n+1], slot.items[n]] = [slot.items[n], slot.items[n+1]]; render(); }
            }));
            items.append(details);
          });
          const exercises = element('details');
          exercises.open = openExercises.has(slot);
          exercises.addEventListener('toggle', () => {
            if (exercises.open) openExercises.add(slot); else openExercises.delete(slot);
          });
          exercises.append(element('summary', 'Exercises (' + slot.items.length + ')'), items);
          card.append(exercises);
          const select = element('select');
          select.setAttribute('aria-label', 'Choose exercise');
          select.append(new Option('Choose exercise', ''));
          const search = element('input');
          search.type = 'search'; search.placeholder = 'Find an exercise or muscle';
          search.setAttribute('aria-label', 'Find an exercise or muscle');
          const resultStatus = element('p', '', 'muted');
          resultStatus.setAttribute('role', 'status');
          const filter = () => {
            const matches = data.exercises.filter(e => !e.archived_at
              && !slot.items.some(i => i.exercise_id === e.id)
              && window.GymExerciseSearch.matches(e.search_text || e.display_name, search.value));
            // Rebuild options for browsers that ignore hidden on option elements.
            select.replaceChildren(new Option('Choose exercise', ''));
            matches.forEach(e => select.append(new Option(e.display_name, String(e.id))));
            if (search.value.trim() && matches.length) select.value = String(matches[0].id);
            resultStatus.textContent = search.value.trim() ? matches.length + ' exercises found' : '';
          };
          ['input','search','change'].forEach(event => search.addEventListener(event, filter));
          search.addEventListener('keydown', event => {
            if (event.key === 'Enter') { event.preventDefault(); select.focus(); }
          });
          filter();
          exercises.append(search, resultStatus, select, button('Add exercise', () => {
            if (!select.value) return;
            openExercises.add(slot); slot.items.push({exercise_id: Number(select.value)}); render();
          }));
        }
        const actions = element('div', '', 'saved-actions');
        const up = button('↑ Up', () => move(index, index - 1)); up.disabled = index === 0;
        const down = button('↓ Down', () => move(index, index + 1)); down.disabled = index === slots.length - 1;
        actions.append(up, down, button('Remove day', () => {
          if (slots.length <= 1 || (!slot.rest && slots.filter(s => !s.rest).length <= 1)) {
            say('Keep at least one workout day.'); return;
          }
          slots.splice(index, 1); render();
        }));
        card.append(actions); list.append(card);
      });
      sync();
    }
    const add = slot => {
      if (slots.length >= 28) { say('A cycle can contain up to 28 days.'); return; }
      slots.push(slot); render();
    };
    form.querySelector('[data-add-workout]').onclick = () => add({name:'Workout ' + (slots.filter(s => !s.rest).length + 1), items:[]});
    form.querySelector('[data-add-rest]').onclick = () => add({rest:true});
    window.GymPointerDrag?.bind(document, '[data-slot-index]', {
      ignore:'button,input,select,label,a',
      immediate:(_card, event) => Boolean(event.target.closest('[data-saved-grip]')),
      accept:(_card, event) => Boolean(event.target.closest('[data-saved-grip]')),
      onStart:() => {},
      autoScroll:point => {
        if (point.y < 48) window.scrollBy(0, -8);
        else if (point.y > window.innerHeight - 64) window.scrollBy(0, 8);
      },
      onMove:(card, point) => {
        const target = document.elementFromPoint(point.x, point.y)?.closest('[data-slot-index]');
        if (target && list.contains(target) && target !== card) {
          const from = Number(card.dataset.slotIndex), to = Number(target.dataset.slotIndex);
          const rect = target.querySelector('.saved-title').getBoundingClientRect();
          const middle = rect.top + rect.height / 2;
          if ((from < to && point.y < middle - 8) || (from > to && point.y > middle + 8)) return;
          // Keep the dragged DOM node alive until drop.
          list.insertBefore(card, from < to ? target.nextSibling : target);
          Array.from(list.children).forEach((el, i) => { el.dataset.slotIndex = String(i); });
        }
      },
      onDrop:() => {
        slots = Array.from(list.children).map(el => slots[Number(el.dataset.originalIndex)]);
        render(); say('Order changed. Save to keep it.');
      },
      onCancel:() => render()
    });
    render();
    form.addEventListener('submit', event => {
      sync();
      if (!slots.some(s => !s.rest)) { event.preventDefault(); say('Add a workout day.'); }
    });
  }
  document.addEventListener('DOMContentLoaded', init);
  document.addEventListener('app:navigated', init);
})();