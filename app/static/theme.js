/* Apply before the stylesheet is loaded, so a saved theme never flashes the wrong palette. */
(() => {
  const key = 'mealio-theme';
  const system = matchMedia('(prefers-color-scheme: dark)');
  const modes = ['light','system','dark'];
  let preference = 'system';
  try {
    const saved = localStorage.getItem(key);
    if (modes.includes(saved)) preference = saved;
  } catch (_) { /* Storage may be disabled; theme still works for this session. */ }
  function apply() {
    document.documentElement.dataset.theme = preference === 'system' ? (system.matches ? 'dark' : 'light') : preference;
  }
  window.mealioTheme = {
    get preference() { return preference; },
    set(mode) {
      if (!modes.includes(mode)) return;
      preference = mode;
      try { localStorage.setItem(key, mode); } catch (_) {}
      apply();
    }
  };
  system.addEventListener('change', apply);
  apply();
})();
