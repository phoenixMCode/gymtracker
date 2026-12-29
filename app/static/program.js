(() => {
  const initializedRoots = new WeakSet();
  function revealSection() {
    const target = document.getElementById(location.hash.slice(1));
    if (!target) return;
    for (let node = target; node; node = node.parentElement) {
      if (node.tagName === 'DETAILS') node.open = true;
    }
    target.scrollIntoView({block:'start'});
  }

  function initProgram() {
    const root = document.querySelector('[data-phase-presets]');
    if (!root || initializedRoots.has(root)) return;
    initializedRoots.add(root);

    const librarySearch = document.getElementById('library-search');
    const filterLibrary = () => {
      let count = 0;
      document.querySelectorAll('.exercise-entry').forEach(entry => {
        const match = window.GymExerciseSearch.matches(entry.dataset.search || entry.dataset.name, librarySearch.value);
        entry.hidden = !match;
        if (match) count++;
      });
      const status = document.getElementById('library-search-status');
      if (status) status.textContent = librarySearch.value.trim() ? count + ' exercises found' : '';
    };
    if (librarySearch) {
      ['input','search','change'].forEach(event => librarySearch.addEventListener(event, filterLibrary));
      filterLibrary();
    }

    const focusInput = document.getElementById('focus');
    const groupsInput = document.getElementById('muscle_groups');
    const matches = document.getElementById('creation-matches');
    const showMuscleMatches = () => {
      if (!matches || !focusInput || !groupsInput) return;
      const selected = (focusInput.value.trim() || groupsInput.value).toLowerCase()
        .split(',').map(value => value.trim()).filter(Boolean);
      matches.replaceChildren();
      if (!selected.length) return;
      const seen = new Set();
      for (const entry of document.querySelectorAll('.exercise-entry')) {
        const muscles = entry.dataset.muscles.toLowerCase().split(',');
        const name = entry.dataset.name.toLowerCase();
        if (!selected.some(tag => muscles.includes(tag)) || seen.has(name) || seen.size >= 6) continue;
        if (!seen.size) {
          const title = document.createElement('p');
          title.textContent = 'Existing exercises for these muscles:';
          matches.append(title);
        }
        seen.add(name);
        const link = document.createElement('a');
        link.href = `#${entry.id}`;
        link.textContent = entry.dataset.name;
        link.addEventListener('click', () => { entry.hidden = false; entry.open = true; });
        const line = document.createElement('p');
        line.append(link);
        matches.append(line);
      }
      if (!seen.size) matches.textContent = 'No existing exercise has these tags yet. Your new exercise will be included in future matches.';
    };
    focusInput?.addEventListener('input', showMuscleMatches);
    groupsInput?.addEventListener('input', showMuscleMatches);

    const phaseKind = document.getElementById('phase-kind');
    const preview = document.getElementById('phase-preview');
    if (phaseKind && preview) {
      let presets = {};
      try { presets = JSON.parse(root.dataset.phasePresets || '{}'); } catch { /* Keep the custom phase description. */ }
      const updatePreview = () => {
        const preset = presets[phaseKind.value];
        preview.textContent = preset
          ? [['compound','Compounds'],['accessory','Accessories'],['explosive','Olympic lifts']].map(([key,label]) => {
              const [sets,low,high] = preset[key];
              return `${label}: ${sets} sets x ${low}-${high} reps`;
            }).join(' | ')
          : 'Custom phase: keep manual set and rep targets.';
      };
      phaseKind.addEventListener('change', updatePreview);
      updatePreview();
    }
  }

  window.addEventListener('hashchange', revealSection);
  document.addEventListener('DOMContentLoaded', () => { revealSection(); initProgram(); });
  document.addEventListener('app:navigated', () => { revealSection(); initProgram(); });
})();
