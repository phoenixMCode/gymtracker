(() => {
  function normalize(value) {
    return String(value || '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
  }
  function matches(text, query) {
    const haystack = normalize(text);
    return normalize(query).split(/\s+/).filter(Boolean).every(word => haystack.includes(word));
  }
  const api = {normalize, matches};
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  if (typeof window !== 'undefined') window.GymExerciseSearch = api;
})();
