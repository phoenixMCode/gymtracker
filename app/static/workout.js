(() => {
  const boundWorkouts = new WeakSet();
  const boundCardioManagers = new WeakSet();
  const storageAvailable = {value: true};

  function initCardioManager() {
    const manager = document.querySelector('[data-cardio-entry-manager]');
    if (!manager || boundCardioManagers.has(manager)) return;
    boundCardioManagers.add(manager);
    const toggle = manager.querySelector('[data-cardio-edit-toggle]');
    if (!toggle) return;
    toggle.addEventListener('click', () => {
      const editing = toggle.getAttribute('aria-pressed') !== 'true';
      toggle.setAttribute('aria-pressed', String(editing));
      toggle.textContent = editing ? 'Done editing' : 'Edit sessions';
      manager.querySelectorAll('[data-cardio-view]').forEach(view => { view.hidden = editing; });
      manager.querySelectorAll('[data-cardio-edit]').forEach(form => { form.hidden = !editing; });
    });
    manager.addEventListener('submit', event => {
      if (event.submitter?.matches('[data-cardio-delete-button]') && !window.confirm('Remove this cardio session?')) {
        event.preventDefault();
      }
    });
  }

  function repaintElapsed() {
    document.querySelectorAll('[data-elapsed-timer]').forEach(elapsed => {
      const startedAt = Date.parse(elapsed.dataset.startedAt);
      if (!Number.isFinite(startedAt)) {
        elapsed.textContent = 'Time unavailable';
        elapsed.dataset.timerState = 'failed';
        return;
      }
      const totalSeconds = Math.max(0, Math.floor((Date.now() - startedAt) / 1000));
      const hours = Math.floor(totalSeconds / 3600);
      const minutes = Math.floor((totalSeconds % 3600) / 60);
      const seconds = totalSeconds % 60;
      elapsed.textContent = `${String(hours).padStart(2, '0')}:${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`;
    });
  }

  function syncElapsedClock() {
    if (!document.querySelector('[data-elapsed-timer]')) {
      if (window.workoutClockInterval) window.clearInterval(window.workoutClockInterval);
      window.workoutClockInterval = null;
      return;
    }
    repaintElapsed();
    if (!window.workoutClockInterval) window.workoutClockInterval = window.setInterval(repaintElapsed, 1000);
  }

  function makeIdempotencyKey() {
    if (window.crypto && typeof window.crypto.randomUUID === 'function') {
      return window.crypto.randomUUID();
    }
    if (window.crypto && typeof window.crypto.getRandomValues === 'function') {
      const bytes = new Uint8Array(24);
      window.crypto.getRandomValues(bytes);
      return Array.from(bytes, value => value.toString(16).padStart(2, '0')).join('');
    }
    throw new Error('Secure random keys are unavailable in this browser.');
  }

  function initWorkout() {
    initCardioManager();
    syncElapsedClock();
    const page = document.querySelector('[data-workout-session-id]');
    if (!page) return;
    if (boundWorkouts.has(page)) return;
    boundWorkouts.add(page);

    const firstExerciseButton = page.querySelector('[data-open-first-exercise]');
    const firstExercisePanel = page.querySelector('[data-first-exercise-panel]');
    if (firstExerciseButton && firstExercisePanel) {
      firstExercisePanel.dataset.launcherReady = 'true';
      firstExerciseButton.addEventListener('click', () => {
        firstExercisePanel.open = true;
        firstExercisePanel.scrollIntoView({behavior:'smooth', block:'center'});
        window.setTimeout(() => firstExercisePanel.querySelector('select[name="exercise_id"]')?.focus(), 120);
      });
    }

    const sessionId = page.dataset.workoutSessionId;
    const account = window.workoutAccount || 'local';
    const storageKey = account === 'local' ? `workout-state-${sessionId}` : `workout-state-${account}-${sessionId}`;
    const form = page.querySelector('[data-set-form]');
    if (!form) return;
    const reps = form.elements.reps;
    const load = form.elements.load;
    const units = form.elements.units;
    const setKind = form.elements.set_kind;
    const rpe = form.elements.rpe;
    const rir = form.elements.rir;
    const exerciseInput = form.elements.exercise_id;
    const saveButton = page.querySelector('[data-save-button]');
    const saveStatus = page.querySelector('[data-set-status]');
    const exerciseCards = Array.from(page.querySelectorAll('[data-exercise-card]'));
    const exercises = exerciseCards.map(card => ({
      id: card.dataset.exerciseId,
      name: card.dataset.exerciseName,
      reps: card.dataset.reps,
      load: card.dataset.load,
      units: card.dataset.units,
      targetSets: card.dataset.targetSets ? Number(card.dataset.targetSets) : null,
      targetRepsMin: card.dataset.targetRepsMin,
      targetRepsMax: card.dataset.targetRepsMax,
      fixedSets: card.dataset.fixedSets === 'true',
      extra: card.dataset.extra === 'true',
      comparables: card.querySelector('[data-comparable-sets]'),
    }));
    const sets = Array.from(page.querySelectorAll('[data-set-list] [data-set-id]')).map(row => ({
      id: Number(row.dataset.setId),
      set_order: Number(row.dataset.setOrder),
      exercise_id: row.dataset.exerciseId,
      set_kind: row.dataset.setKind,
      idempotency_key: row.dataset.idempotencyKey,
      element: row,
    })).sort((first, second) => first.set_order - second.set_order || first.id - second.id);
    const progressCopy = page.querySelector('[data-progress-copy]');
    const progressSummary = page.querySelector('[data-workout-progress-summary]');
    const progressSegments = Array.from(page.querySelectorAll('[data-progress-exercise]'));
    const checkmarks = page.querySelector('[data-set-checkmarks]');
    const celebration = page.querySelector('[data-workout-celebration]');
    const activeComparables = page.querySelector('[data-active-comparables]');
    const noComparables = page.querySelector('[data-no-comparables]');
    const targetCopy = page.querySelector('[data-current-target]');
    const exerciseTitle = page.querySelector('[data-current-exercise-name]');
    const previousButton = page.querySelector('[data-previous-exercise]');
    const nextButton = page.querySelector('[data-next-exercise]');
    const completeButton = page.querySelector('[data-complete-exercise]');
    const completeStatus = page.querySelector('[data-exercise-complete-status]');
    const finishForm = page.querySelector('[data-finish-form]');
    const finishWarning = page.querySelector('[data-finish-warning]');
    const discardButton = page.querySelector('[data-discard-draft]');
    const setManagement = page.querySelector('[data-set-management]');
    const keyInput = form.elements.idempotency_key;

    let state = {version: 1, selected: '', drafts: {}, completed: [], pending: null};
    let keyExerciseId = '';
    try {
      const stored = window.localStorage.getItem(storageKey) || window.sessionStorage.getItem(storageKey);
      if (stored) {
        const parsed = JSON.parse(stored);
        if (parsed && parsed.version === 1) state = {...state, ...parsed};
      }
    } catch (error) {
      storageAvailable.value = false;
      saveStatus.textContent = 'Draft storage is unavailable; keep this page open to preserve edits.';
      saveStatus.dataset.state = 'failed';
    }
    if (!state.drafts || typeof state.drafts !== 'object') state.drafts = {};
    Object.keys(state.drafts).forEach(id => {
      if (!exercises.some(exercise => exercise.id === id) && state.pending?.exerciseId !== id) {
        delete state.drafts[id];
      }
    });
    if (!Array.isArray(state.completed)) state.completed = [];

    const serverCompleted = page.dataset.completedExerciseIds ? JSON.parse(page.dataset.completedExerciseIds).map(String) : [];
    state.completed = serverCompleted;

    function persistState() {
      if (!storageAvailable.value) return;
      try {
        window.localStorage.setItem(storageKey, JSON.stringify(state));
      } catch (error) {
        storageAvailable.value = false;
        saveStatus.textContent = 'Draft storage is unavailable; edits are only preserved on this page.';
        saveStatus.dataset.state = 'failed';
      }
    }

    async function persistExerciseCompletion(exerciseId, completed) {
      const token = page.querySelector('input[name="csrf_token"]')?.value;
      const controller = new AbortController();
      const timeout = window.setTimeout(() => controller.abort(), 15000);
      try {
        const response = await fetch(`/sessions/${sessionId}/exercises/${exerciseId}/completion`, {
          method: 'POST',
          credentials: 'same-origin',
          headers: {'Content-Type': 'application/x-www-form-urlencoded'},
          body: new URLSearchParams({csrf_token: token, completed: String(completed)}),
          signal: controller.signal,
        });
        if (!response.ok || !(await response.json()).ok) throw new Error('Exercise completion was not confirmed.');
      } finally {
        window.clearTimeout(timeout);
      }
    }

    function currentExercise() {
      return exercises.find(exercise => exercise.id === exerciseInput.value) || exercises[0];
    }

    function readValues() {
      return {
        reps: reps.value,
        load: load.value,
        units: units.value,
        set_kind: setKind.value,
        rpe: rpe.value,
        rir: rir.value,
      };
    }

    function writeValues(values) {
      reps.value = values.reps || '';
      const targetUnits = window.appDisplayUnits?.() || 'lb';
      const sourceUnits = values.units || targetUnits;
      const rawLoad = values.load || '';
      load.value = rawLoad && sourceUnits !== targetUnits && window.convertWorkoutWeight
        ? String(Math.round(window.convertWorkoutWeight(rawLoad, sourceUnits, targetUnits) * 10) / 10)
        : rawLoad;
      units.value = targetUnits;
      setKind.value = values.set_kind || 'work';
      rpe.value = values.rpe || '';
      rir.value = values.rir || '';
    }

    function setSaveStatus(message, status) {
      saveStatus.textContent = message;
      saveStatus.dataset.state = status;
    }

    function setFieldsDisabled(disabled) {
      form.querySelectorAll('[data-draft-field]').forEach(field => {
        field.disabled = disabled;
      });
    }

    function saveCurrentDraft() {
      if (!page.isConnected) return;
      const exercise = currentExercise();
      if (!exercise) return;
      state.selected = exercise.id;
      if (!state.drafts || typeof state.drafts !== 'object') state.drafts = {};
      state.drafts[exercise.id] = {...readValues(), key: keyInput.value, dirty: state.drafts[exercise.id]?.dirty === true};
      persistState();
    }

    function setValuesFromRecommendation(exercise) {
      writeValues({
        reps: exercise.reps,
        load: exercise.load,
        units: exercise.units,
        set_kind: 'work',
        rpe: '',
        rir: '',
      });
    }

    function loggedWorkSets(exerciseId) {
      return sets.filter(set => set.exercise_id === exerciseId && set.set_kind === 'work').length;
    }

    function exerciseIsComplete(exercise) {
      return state.completed.includes(exercise.id);
    }

    function allExercisesComplete() {
      return exercises.length > 0 && exercises.every(exerciseIsComplete);
    }

    function updateDock() {
      const complete = Boolean(currentExercise() && exerciseIsComplete(currentExercise()));
      const finished = allExercisesComplete() && !pending;
      saveButton.type = finished ? 'button' : 'submit';
      saveButton.textContent = submitting ? 'Saving…' : pending ? 'Retry save' : finished ? 'Complete Workout' : 'Save Set';
      saveButton.disabled = submitting || completing;
      completeButton.disabled = Boolean(pending || submitting || completing);
      completeButton.textContent = complete ? 'Mark Exercise Incomplete' : 'Complete Exercise';
      completeButton.setAttribute('aria-pressed', String(complete));
      const earlyFinish = finishForm.querySelector('.finish-workout-button');
      if (earlyFinish) earlyFinish.hidden = finished;
    }

    function updateProgress() {
      exercises.forEach((exercise, index) => {
        const segment = progressSegments[index];
        if (!segment) return;
        const complete = exerciseIsComplete(exercise);
        segment.toggleAttribute('data-complete', complete);
        segment.setAttribute('aria-current', String(exercise.id === exerciseInput.value));
        segment.textContent = complete ? '✓' : String(index + 1);
      });
      const index = Math.max(0, exercises.findIndex(exercise => exercise.id === exerciseInput.value));
      progressCopy.textContent = `Exercise ${index + 1} of ${exercises.length}`;
      progressSummary.textContent = `${sets.length} ${sets.length === 1 ? 'set' : 'sets'} logged`;
      const exercise = currentExercise();
      const count = exercise ? loggedWorkSets(exercise.id) : 0;
      const target = exercise?.targetSets;
      checkmarks.replaceChildren();
      const slotCount = Math.max(target || 0, count + 1, 1);
      for (let slot = 0; slot < slotCount; slot += 1) {
        const mark = document.createElement('span');
        const complete = slot < count;
        mark.className = `set-checkmark${complete ? ' is-saved' : ''}`;
        mark.textContent = complete ? '✓' : String(slot + 1);
        mark.setAttribute('aria-label', complete ? `Set ${slot + 1} saved` : `Set ${slot + 1} not yet saved`);
        checkmarks.append(mark);
      }
      completeStatus.textContent = target !== null
        ? `${count} of ${target} work sets${exercise.fixedSets ? ' · fixed target' : ''}`
        : `${count} work ${count === 1 ? 'set' : 'sets'} logged · adjustable`;
      updateDock();
    }

    function animateSavedSet(exerciseId) {
      if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
      const exerciseSets = sets.filter(set => set.exercise_id === String(exerciseId) && set.set_kind === 'work');
      const mark = checkmarks.children[exerciseSets.length - 1];
      if (!mark) return;
      mark.classList.remove('just-saved');
      void mark.offsetWidth;
      mark.classList.add('just-saved');
      window.setTimeout(() => mark.classList.remove('just-saved'), 700);
      const exercise = exercises.find(item => item.id === String(exerciseId));
      if (exercise?.targetSets !== null && exercise && exerciseSets.length >= exercise.targetSets) {
        celebration?.classList.remove('is-celebrating');
        if (celebration) {
          void celebration.offsetWidth;
          celebration.classList.add('is-celebrating');
          window.setTimeout(() => celebration.classList.remove('is-celebrating'), 850);
        }
      }
    }

    function renderExercise(exerciseId, direction = 0) {
      const exercise = exercises.find(item => item.id === exerciseId);
      if (!exercise) return false;
      const focus = page.querySelector('.workout-focus');
      focus.classList.remove('slide-from-left', 'slide-from-right');
      if (direction && !window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
        focus.classList.add(direction > 0 ? 'slide-from-right' : 'slide-from-left');
      }
      exerciseInput.value = exercise.id;
      state.selected = exercise.id;
      exerciseTitle.textContent = exercise.name;
      document.dispatchEvent(new CustomEvent('workout:lift-changed'));
      const targetParts = [];
      if (exercise.targetSets === null) targetParts.push('Sets adjustable');
      else targetParts.push(`${exercise.targetSets} ${exercise.targetSets === 1 ? 'set' : 'sets'}${exercise.fixedSets ? ' · fixed count' : ''}`);
      if (exercise.targetRepsMin && exercise.targetRepsMax) targetParts.push(`${exercise.targetRepsMin}–${exercise.targetRepsMax} reps`);
      if (exercise.extra) targetParts.push('Extra exercise · this workout only');
      targetCopy.textContent = targetParts.join(' · ');
      const draft = state.drafts[exercise.id];
      if (draft) writeValues(draft);
      else setValuesFromRecommendation(exercise);
      if (state.pending?.exerciseId === exercise.id) keyInput.value = state.pending.key;
      else if (draft?.key) keyInput.value = draft.key;
      else if (keyExerciseId && keyExerciseId !== exercise.id) keyInput.value = makeIdempotencyKey();
      keyExerciseId = exercise.id;
      setFieldsDisabled(Boolean(state.pending || completing));

      completeStatus.textContent = '';

      const source = exercise.comparables;
      activeComparables.replaceChildren(...Array.from(source.children).map(item => item.cloneNode(true)));
      noComparables.hidden = activeComparables.children.length > 0;
      previousButton.disabled = exercises.length < 2;
      nextButton.disabled = exercises.length < 2;
      persistState();
      updateProgress();
      return true;
    }

    function hasDirtyDrafts() {
      return Object.values(state.drafts).some(draft => draft && draft.dirty);
    }

    function switchExercise(direction) {
      if (state.pending || completing) {
        setSaveStatus('Resolve the pending request before switching exercises.', 'failed');
        return;
      }
      saveCurrentDraft();
      const currentIndex = exercises.findIndex(exercise => exercise.id === exerciseInput.value);
      if (currentIndex < 0 || exercises.length < 2) return;
      const nextIndex = (currentIndex + direction + exercises.length) % exercises.length;
      renderExercise(exercises[nextIndex].id, direction);
    }

    async function applyExerciseCompletion() {
      if (completing || submitting || state.pending) {
        setSaveStatus('Resolve the pending save before changing exercise completion.', 'failed');
        return;
      }
      const exercise = currentExercise();
      if (!exercise) return;
      const complete = !exerciseIsComplete(exercise);
      if (complete && hasDirtyDrafts()) {
        setSaveStatus('Save or discard your draft before completing the exercise.', 'failed');
        return;
      }
      completing = true;
      setFieldsDisabled(true);
      updateDock();
      try {
        await persistExerciseCompletion(exercise.id, complete);
        if (complete) state.completed.push(exercise.id);
        else state.completed = state.completed.filter(id => id !== exercise.id);
        persistState();
        updateProgress();
        setSaveStatus(complete ? (allExercisesComplete() ? 'All exercises complete.' : 'Exercise marked complete.') : 'Exercise marked incomplete.', 'saved');
        if (complete && !window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
          celebration?.classList.remove('is-celebrating');
          if (celebration) {
            void celebration.offsetWidth;
            celebration.classList.add('is-celebrating');
            window.setTimeout(() => celebration.classList.remove('is-celebrating'), 850);
          }
        }
        if (complete && !allExercisesComplete() && currentExercise().id === exercise.id) {
          const index = exercises.findIndex(item => item.id === exercise.id);
          const next = [...exercises.slice(index + 1), ...exercises.slice(0, index)].find(item => !exerciseIsComplete(item));
          if (next) {
            saveCurrentDraft();
            renderExercise(next.id, 1);
          }
        }
      } catch (error) {
        setSaveStatus('Could not confirm exercise completion. Try again.', 'failed');
      } finally {
        completing = false;
        setFieldsDisabled(Boolean(pending));
        updateDock();
      }
    }

    function appendSavedSet(saved) {
      if (sets.some(set => set.id === saved.id)) return;
      const row = document.createElement('article');
      row.className = 'set-row';
      row.id = `set-${saved.id}`;
      row.dataset.setId = String(saved.id);
      row.dataset.setOrder = String(saved.set_order);
      row.dataset.exerciseId = String(saved.exercise_id);
      row.dataset.setKind = saved.set_kind;
      row.dataset.idempotencyKey = saved.idempotency_key;
      const name = document.createElement('strong');
      name.textContent = saved.display_name;
      const description = document.createElement('span');
      description.textContent = `${saved.reps} reps${saved.load === null ? '' : ` × ${saved.load} ${saved.units}`}`;
      const metadata = document.createElement('small');
      metadata.textContent = `Set ${saved.set_order} · ${saved.set_kind.charAt(0).toUpperCase()}${saved.set_kind.slice(1)}`;
      const attachments = document.createElement('div');
      attachments.className = 'set-attachments';
      const videoLink = document.createElement('a');
      videoLink.href = `/videos?set_id=${saved.id}`;
      videoLink.textContent = 'Attach video';
      attachments.append(videoLink);
      const editor = page.querySelector('[data-set-editor-template]').content.cloneNode(true);
      const editorForm = editor.querySelector('form');
      editorForm.elements.set_id.defaultValue = String(saved.id);
      editorForm.elements.reps.defaultValue = String(saved.reps);
      editorForm.elements.load.defaultValue = saved.load === null ? '' : String(saved.load);
      Array.from(editorForm.elements.units.options).forEach(option => { option.defaultSelected = option.value === saved.units; });
      editorForm.elements.units.value = saved.units;
      row.append(name, description, metadata, editor, attachments);
      page.querySelector('[data-set-list]').prepend(row);
      page.querySelector('.workout-no-sets')?.remove();
      setManagement.hidden = false;
      sets.push({
        id: saved.id,
        set_order: saved.set_order,
        exercise_id: String(saved.exercise_id),
        set_kind: saved.set_kind,
        idempotency_key: saved.idempotency_key,
        element: row,
      });
      page.querySelector('[data-logged-set-count]').textContent = String(sets.length);
    }

    function updatePendingStore() {
      state.pending = pending;
      persistState();
    }

    let pending = state.pending || null;
    let submitting = false;
    let completing = false;
    if (pending) {
      const reconciled = sets.some(set => set.idempotency_key === pending.key);
      if (reconciled) {
        const savedExerciseId = pending.exerciseId;
        pending = null;
        state.pending = null;
        delete state.drafts[savedExerciseId];
        setSaveStatus('Saved. The server confirmed this set after reload.', 'saved');
        persistState();
      } else {
        state.selected = pending.exerciseId;
        state.drafts[pending.exerciseId] = {...pending.values, key: pending.key, dirty: true};
      }
    }

    const requestedExercise = page.dataset.selectedExerciseId;
    const storedExercise = state.selected;
    const lastExercise = page.dataset.lastExerciseId;
    const initialExercise = [pending?.exerciseId, requestedExercise, storedExercise, lastExercise, exercises[0]?.id]
      .find(id => id && exercises.some(exercise => exercise.id === id));
    if (initialExercise) renderExercise(initialExercise);

    if (pending) {
      keyInput.value = pending.key;
      writeValues(pending.values);
      setFieldsDisabled(true);
      saveButton.textContent = 'Retry save';
      setSaveStatus('Save outcome not confirmed. Retry safely reuses the same key and values.', 'failed');
    } else if (storageAvailable.value && state.drafts[exerciseInput.value]?.dirty) {
      setSaveStatus('Unsaved draft restored. Save it before finishing.', 'failed');
    }

    function currentPayload() {
      const payload = new URLSearchParams();
      payload.set('csrf_token', form.elements.csrf_token.value);
      payload.set('session_id', sessionId);
      payload.set('exercise_id', pending.exerciseId);
      payload.set('idempotency_key', pending.key);
      Object.entries(pending.values).forEach(([name, value]) => payload.set(name, value));
      return payload;
    }

    async function submitSet() {
      if (pending && submitting) return;
      if (!pending) {
        const values = readValues();
        pending = {
          exerciseId: exerciseInput.value,
          key: keyInput.value,
          values,
        };
        state.drafts[pending.exerciseId] = {...values, key: pending.key, dirty: true};
        updatePendingStore();
      }
      if (submitting) return;
      submitting = true;
      saveButton.disabled = true;
      saveButton.textContent = 'Saving…';
      setFieldsDisabled(true);
      setSaveStatus('Saving set…', 'pending');
      const controller = new AbortController();
      const timeout = window.setTimeout(() => controller.abort(), 15000);
      try {
        const response = await fetch(form.action, {
          method: 'POST',
          credentials: 'same-origin',
          headers: {'Accept': 'application/json', 'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8'},
          body: currentPayload().toString(),
          signal: controller.signal,
        });
        const result = await response.json();
        if (!response.ok) {
          if (response.status < 500) {
            const failedExercise = pending.exerciseId;
            const failedValues = pending.values;
            const failedKey = pending.key;
            pending = null;
            state.pending = null;
            if (response.status === 409) {
              keyInput.value = makeIdempotencyKey();
              if (state.drafts[failedExercise]) state.drafts[failedExercise].key = keyInput.value;
            } else {
              keyInput.value = failedKey;
              state.drafts[failedExercise] = {...failedValues, key: failedKey, dirty: true};
            }
            setFieldsDisabled(false);
          }
          const message = typeof result.detail === 'string' ? result.detail : 'The set was not accepted.';
          setSaveStatus(`${message} Your values are still here.`, 'failed');
          if (pending) updatePendingStore();
          else persistState();
          return;
        }
        appendSavedSet(result.set);
        const savedExercise = pending.exerciseId;
        const savedWorkSet = result.created === true && result.set.set_kind === 'work';
        pending = null;
        state.pending = null;
        delete state.drafts[savedExercise];
        if (!hasDirtyDrafts()) {
          finishWarning.hidden = true;
          discardButton.hidden = true;
        }
        keyInput.value = result.next_idempotency_key;
        setFieldsDisabled(false);
        setSaveStatus(result.created ? 'Set saved.' : 'Set was already saved; confirmed with the server.', 'saved');
        persistState();
        updateProgress();
        if (savedWorkSet) animateSavedSet(savedExercise);
      } catch (error) {
        const message = error.name === 'AbortError'
          ? 'Save timed out; the server may have received it.'
          : 'Could not confirm the save because the network request failed.';
        setSaveStatus(`${message} Retry safely with the same values.`, 'failed');
        updatePendingStore();
        setFieldsDisabled(true);
      } finally {
        window.clearTimeout(timeout);
        submitting = false;
        updateDock();
      }
    }

    form.addEventListener('submit', event => {
      event.preventDefault();
      if (submitting || completing) return;
      if (!pending && allExercisesComplete()) {
        setSaveStatus('Mark an exercise incomplete to log another set.', 'failed');
        return;
      }
      submitSet();
    });

    form.querySelectorAll('[data-draft-field]').forEach(field => {
      field.addEventListener('input', () => {
        if (pending) return;
        const exercise = currentExercise();
        if (!exercise) return;
        state.drafts[exercise.id] = {...readValues(), key: keyInput.value, dirty: true};
        state.selected = exercise.id;
        persistState();
      });
      field.addEventListener('change', () => {
        if (pending) return;
        const exercise = currentExercise();
        if (!exercise) return;
        state.drafts[exercise.id] = {...readValues(), key: keyInput.value, dirty: true};
        state.selected = exercise.id;
        persistState();
      });
    });

    previousButton.addEventListener('click', () => switchExercise(-1));
    nextButton.addEventListener('click', () => switchExercise(1));
    progressSegments.forEach(segment => segment.addEventListener('click', () => {
      if (pending || completing) {
        setSaveStatus('Resolve the pending request before switching exercises.', 'failed');
        return;
      }
      saveCurrentDraft();
      renderExercise(segment.dataset.progressExercise);
    }));
    completeButton.addEventListener('click', applyExerciseCompletion);
    saveButton.addEventListener('click', event => {
      if (!pending && allExercisesComplete()) {
        event.preventDefault();
        finishForm.requestSubmit();
      }
    });

    const focusArea = page.querySelector('.workout-focus');
    let pointerStart = null;
    focusArea.addEventListener('pointerdown', event => {
      if (!['touch', 'pen'].includes(event.pointerType)
          || event.target.closest('input,select,textarea,button,a,[contenteditable="true"],details,summary')) {
        pointerStart = null;
        return;
      }
      pointerStart = {x: event.clientX, y: event.clientY};
    }, {passive: true});
    focusArea.addEventListener('pointerup', event => {
      if (!pointerStart) return;
      const dx = event.clientX - pointerStart.x;
      const dy = event.clientY - pointerStart.y;
      pointerStart = null;
      if (event.target.closest('input,select,textarea,button,a,[contenteditable="true"],details,summary')) return;
      if (Math.abs(dx) < 70 || Math.abs(dx) < Math.abs(dy) * 1.35) return;
      switchExercise(dx < 0 ? 1 : -1);
    }, {passive: true});
    focusArea.addEventListener('pointercancel', () => { pointerStart = null; }, {passive: true});

    const extraSelect = page.querySelector('#extra-exercise-id');
    const extraSearch = page.querySelector('#extra-exercise-search');
    if (extraSelect && extraSearch) {
      const originalOptions = Array.from(extraSelect.options).map(option => ({
        value: option.value,
        label: option.textContent,
      }));
      extraSearch.addEventListener('input', () => {
        const query = extraSearch.value.trim().toLocaleLowerCase();
        const matches = originalOptions.filter(option => !option.value || option.label.toLocaleLowerCase().includes(query));
        extraSelect.replaceChildren(...matches.map(option => {
          const node = document.createElement('option');
          node.value = option.value;
          node.textContent = option.label;
          node.disabled = !option.value;
          return node;
        }));
        extraSelect.value = '';
      });
    }

    let substitutionRequest = 0;
    const substitutionPanel = page.querySelector('#substitution-panel');
    const originalSelect = page.querySelector('#original_exercise_id');
    const substituteSelect = page.querySelector('#substitute_exercise_id');
    const substituteReason = page.querySelector('#substitution-reason');
    const applySubstitution = page.querySelector('#apply-substitution');
    async function loadSubstitutions(exerciseId) {
      const requestId = ++substitutionRequest;
      substituteSelect.disabled = true;
      applySubstitution.disabled = true;
      substituteReason.textContent = 'Finding matching exercises…';
      try {
        const response = await fetch(`/exercises/${encodeURIComponent(exerciseId)}/substitutions`, {
          credentials: 'same-origin',
          cache: 'no-store',
        });
        if (!response.ok) throw new Error(`Request failed (${response.status})`);
        const matches = await response.json();
        if (requestId !== substitutionRequest) return;
        substituteSelect.replaceChildren();
        matches.forEach(match => {
          const option = document.createElement('option');
          option.value = String(match.id);
          option.textContent = match.name;
          option.dataset.reason = match.reason;
          substituteSelect.append(option);
        });
        substituteSelect.disabled = matches.length === 0;
        applySubstitution.disabled = matches.length === 0;
        substituteSelect.onchange = () => {
          substituteReason.textContent = substituteSelect.selectedOptions[0]?.dataset.reason || '';
        };
        substituteReason.textContent = matches.length
          ? 'Ranked by shared specific muscles, then groups and equipment. Review suitability before applying.'
          : 'No matching muscles yet. Add or edit muscle tags in Program.';
      } catch (error) {
        if (requestId === substitutionRequest) {
          substituteReason.textContent = `Could not load matches: ${error.message}. Close and reopen this section to retry.`;
        }
      }
    }
    if (substitutionPanel && originalSelect) {
      substitutionPanel.addEventListener('toggle', () => {
        if (substitutionPanel.open) loadSubstitutions(originalSelect.value);
      });
      originalSelect.addEventListener('change', () => loadSubstitutions(originalSelect.value));
    }

    if (window.location.hash === '#saved-sets') page.querySelector('[data-session-history]').open = true;
    const undoForm = page.querySelector('[data-undo-form]');
    page.addEventListener('submit', event => {
      if (!event.target.matches('[data-edit-form], [data-undo-form]')) return;
      if (pending || submitting || completing) {
        event.preventDefault();
        setSaveStatus('Resolve the pending save before changing logged sets.', 'failed');
        return;
      }
      if (event.submitter?.matches('[data-delete-set-button]') && !window.confirm('Delete this saved set?')) {
        event.preventDefault();
        return;
      }
      saveCurrentDraft();
    });
    page.addEventListener('click', event => {
      if (event.target.closest('.saved-sets-link')) {
        page.querySelector('[data-session-history]').open = true;
      }
      const cancel = event.target.closest('[data-cancel-set-edit]');
      if (!cancel) return;
      const editor = cancel.closest('details');
      editor.querySelector('form').reset();
      editor.open = false;
    });
    if (undoForm) {
      undoForm.addEventListener('submit', event => {
        const latest = sets.at(-1);
        if (latest?.element) {
          const undoneExerciseId = latest.exercise_id;
          const savedDraft = state.drafts[undoneExerciseId];
          if (savedDraft) savedDraft.dirty = true;
          if (state.pending?.key === latest.idempotency_key) {
            event.preventDefault();
            setSaveStatus('Resolve the pending save before undoing a set.', 'failed');
          }
        }
      });
    }

    discardButton.addEventListener('click', () => {
      if (pending) return;
      state.drafts = {};
      persistState();
      finishWarning.hidden = true;
      discardButton.hidden = true;
      setSaveStatus('Unsaved drafts discarded.', 'saved');
    });
    finishForm.addEventListener('submit', event => {
      if (pending || submitting || completing) {
        event.preventDefault();
        finishWarning.textContent = 'A set save is still pending or unconfirmed. Retry it before finishing.';
        finishWarning.hidden = false;
        discardButton.hidden = true;
        form.scrollIntoView({behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'center'});
        return;
      }
      if (hasDirtyDrafts()) {
        event.preventDefault();
        finishWarning.textContent = 'You have unsaved set values. Save them, or explicitly discard the unsaved draft before finishing.';
        finishWarning.hidden = false;
        discardButton.hidden = false;
        setSaveStatus('Unsaved set values. Mark the exercise incomplete to save, or discard the draft below.', 'failed');
        form.scrollIntoView({behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'center'});
      }
    });

    window.addEventListener('pagehide', saveCurrentDraft, {once: true});

  }

  document.addEventListener('DOMContentLoaded', initWorkout);
  document.addEventListener('app:navigated', initWorkout);
  document.addEventListener('visibilitychange', syncElapsedClock);
  window.addEventListener('pageshow', syncElapsedClock);
})();
