(() => {
  const controllers = new WeakMap();

  function bind(root, selector, options) {
    let bySelector = controllers.get(root);
    if (!bySelector) controllers.set(root, bySelector = new Map());
    const existing = bySelector.get(selector);
    if (existing) {
      existing.configure(options);
      return existing;
    }

    let config = options;
    let active = null;
    let frame = 0;
    const suppressedClicks = new WeakMap();
    const documentNode = root.nodeType === 9 ? root : root.ownerDocument;

    function stopFrame() {
      if (frame) window.cancelAnimationFrame(frame);
      frame = 0;
    }

    function clearDrag(state) {
      if (state.timer) window.clearTimeout(state.timer);
      documentNode.removeEventListener('pointermove', state.move);
      documentNode.removeEventListener('pointermove', state.watchScroll);
      documentNode.removeEventListener('pointerup', state.finish);
      documentNode.removeEventListener('pointercancel', state.cancel);
      documentNode.removeEventListener('calendar:pinchstart', state.pinch);
      stopFrame();
      state.item.classList.remove('is-holding', 'is-dragging');
      state.ghost?.remove();
      if (active === state) active = null;
    }

    function end(state, event, reason = '') {
      if (active !== state || event.pointerId !== state.pointerId) return;
      if (state.dragging) suppressedClicks.set(state.item, Date.now() + 600);
      if (reason || event.type === 'pointercancel') {
        config.onCancel?.(state.item, reason || 'pointercancel', state);
      } else if (state.dragging) {
        config.onDrop?.(state.item, state.point, event, state);
      }
      clearDrag(state);
    }

    function begin(state) {
      if (state.timer) window.clearTimeout(state.timer);
      state.timer = 0;
      state.held = true;
      state.item.classList.remove('is-holding');
      documentNode.removeEventListener('pointermove', state.watchScroll);
      documentNode.addEventListener('pointermove', state.move, {passive:false});
    }

    function startGhost(state) {
      const rect = state.item.getBoundingClientRect();
      const style = getComputedStyle(state.item);
      state.anchorLeft = rect.left;
      state.anchorTop = state.startY - rect.top;
      state.ghost = state.item.cloneNode(true);
      state.ghost.classList.remove('is-holding', 'is-dragging');
      state.ghost.classList.add('calendar-drag-ghost');
      state.ghost.setAttribute('aria-hidden', 'true');
      state.ghost.setAttribute('inert', '');
      state.ghost.removeAttribute('id');
      state.ghost.style.boxSizing = 'border-box';
      state.ghost.style.width = `${rect.width}px`;
      state.ghost.style.height = `${rect.height}px`;
      state.ghost.style.borderRadius = style.borderRadius;
      state.ghost.style.border = style.border;
      state.ghost.style.background = style.background;
      state.ghost.style.left = '0';
      state.ghost.style.top = '0';
      state.ghost.removeAttribute('draggable');
      state.ghost.querySelectorAll('[id]').forEach(node => node.removeAttribute('id'));
      documentNode.body.append(state.ghost);
      state.item.classList.add('is-dragging');
      state.dragging = true;
      suppressedClicks.set(state.item, Date.now() + 600);
      config.onStart?.(state.item, state);
    }

    function update(state, event, isFrame = false) {
      const vertical = config.axis === 'vertical';
      if (!state.dragging) {
        const distance = vertical ? Math.abs(event.clientY - state.startY) : Math.hypot(event.clientX - state.startX, event.clientY - state.startY);
        if (distance < 8) return;
        startGhost(state);
      }
      state.point = {x:vertical ? state.startX : event.clientX, y:event.clientY};
      const x = vertical ? state.anchorLeft : event.clientX + 12;
      const y = vertical ? event.clientY - state.anchorTop : event.clientY + 12;
      state.ghost.style.transform = 'translate3d(' + x + 'px, ' + y + 'px, 0)';
      if (!isFrame) event.preventDefault();
      config.onMove?.(state.item, state.point, event, state);
      if (!frame) {
        const tick = () => {
          frame = 0;
          if (!active || !active.dragging) return;
          config.autoScroll?.(active.point, active);
          config.onMove?.(active.item, active.point, null, active);
          frame = window.requestAnimationFrame(tick);
        };
        frame = window.requestAnimationFrame(tick);
      }
    }

    function pointerdown(event) {
      if (active || event.button !== 0 || !(event.target instanceof Element)) return;
      const item = event.target.closest(selector);
      if (!item || !root.contains(item) || config.ignore && event.target.closest(config.ignore)) return;
      if (config.accept && !config.accept(item, event)) return;
      const state = {
        item, pointerId:event.pointerId, startX:event.clientX, startY:event.clientY,
        point:{x:event.clientX, y:event.clientY}, held:event.pointerType !== 'touch' || Boolean(config.immediate?.(item, event)),
        dragging:false, ghost:null, timer:0,
      };
      state.move = moveEvent => {
        if (moveEvent.pointerId === state.pointerId) update(state, moveEvent);
      };
      state.watchScroll = moveEvent => {
        if (moveEvent.pointerId !== state.pointerId) return;
        state.point = {x:moveEvent.clientX, y:moveEvent.clientY};
        if (Math.hypot(moveEvent.clientX - state.startX, moveEvent.clientY - state.startY) <= 8) return;
        if (config.onPendingMove?.(state.item, state.point, moveEvent, state)) {
          state.blockDrag = true;
          if (state.timer) window.clearTimeout(state.timer);
          state.timer = 0;
          return;
        }
        end(state, moveEvent, 'scroll');
      };
      state.finish = endEvent => end(state, endEvent);
      state.cancel = endEvent => end(state, endEvent, 'pointercancel');
      state.pinch = () => end(state, {pointerId:state.pointerId, type:'pointercancel'}, 'pinch');
      active = state;
      documentNode.addEventListener('pointerup', state.finish);
      documentNode.addEventListener('pointercancel', state.cancel);
      documentNode.addEventListener('calendar:pinchstart', state.pinch);
      if (state.held) begin(state);
      else {
        documentNode.addEventListener('pointermove', state.watchScroll, {passive:!config.onPendingMove});
        state.timer = window.setTimeout(() => { if (active === state && !state.blockDrag) begin(state); }, 220);
      }
    }

    function click(event) {
      if (!(event.target instanceof Element)) return;
      const item = event.target.closest(selector);
      if (item && Date.now() < (suppressedClicks.get(item) || 0)) {
        event.preventDefault();
        event.stopPropagation();
        suppressedClicks.delete(item);
      }
    }

    root.addEventListener('pointerdown', pointerdown);
    root.addEventListener('click', click, true);
    const controller = {configure(next) { config = next; }};
    bySelector.set(selector, controller);
    return controller;
  }

  window.GymPointerDrag = {bind};
})();
