(() => {
  const readPreference = () => {
    const match = document.cookie.match(/(?:^|;\s*)display_units=(lb|kg)(?:;|$)/);
    return match ? match[1] : 'lb';
  };
  const convert = (value, source, target) => {
    const numeric = Number(value);
    if (!Number.isFinite(numeric) || source === target) return numeric;
    return source === 'kg' ? numeric * 2.2046226218 : numeric / 2.2046226218;
  };
  const format = value => {
    const rounded = Math.round(value * 10) / 10;
    return Number.isInteger(rounded) ? String(rounded) : rounded.toFixed(1);
  };
  window.appDisplayUnits = readPreference;
  window.convertWorkoutWeight = convert;

  function applyDisplayUnits() {
    const target = readPreference();
    document.querySelectorAll('[data-display-unit]').forEach(field => {
      const form = field.form || field.closest('form');
      if (!form) {
        field.value = target;
        return;
      }
      form.querySelectorAll('[data-weight-input]').forEach(input => {
        const source = input.dataset.unitsApplied || field.value || target;
        if (input.value.trim() && source !== target) input.value = format(convert(input.value, source, target));
        input.dataset.unitsApplied = target;
      });
      field.value = target;
    });

    document.querySelectorAll('[data-exercise-card][data-load]').forEach(card => {
      const source = card.dataset.units;
      if (source && card.dataset.load && source !== target) card.dataset.load = format(convert(card.dataset.load, source, target));
      card.dataset.units = target;
    });

    document.querySelectorAll('[data-weight-value]').forEach(value => {
      const source = value.dataset.weightUnits;
      const original = value.dataset.weightOriginal ?? value.dataset.weightValue;
      const originalUnits = value.dataset.weightOriginalUnits ?? source;
      if (original === undefined || !originalUnits) return;
      value.dataset.weightOriginal = original;
      value.dataset.weightOriginalUnits = originalUnits;
      const shown = format(convert(original, originalUnits, target));
      const number = value.querySelector('[data-weight-number]');
      const units = value.querySelector('[data-weight-unit-label]');
      if (number) number.textContent = shown;
      if (units) units.textContent = target;
      else value.textContent = `${shown} ${target}`;
      value.dataset.weightUnits = target;
    });

    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) {
      const node = walker.currentNode;
      if (!node.nodeValue || node.parentElement?.closest('script,style,textarea,[data-weight-value]')) continue;
      if (/\d[^\n]*\b(?:kg|lb)\b/i.test(node.nodeValue)) nodes.push(node);
    }
    nodes.forEach(node => {
      node.nodeValue = node.nodeValue.replace(/(^|[^\w.])([+-]?\d[\d,]*(?:\.\d+)?)\s*(kg|lb)\b/gi, (match, prefix, raw, source) => {
        const value = Number(raw.replaceAll(',', ''));
        return `${prefix}${format(convert(value, source.toLowerCase(), target))} ${target}`;
      });
    });
  }

  document.addEventListener('DOMContentLoaded', applyDisplayUnits);
  document.addEventListener('app:navigated', applyDisplayUnits);
})();
