/* Resolve the initial theme before CSS loads; thereafter the choice is manual. */
(() => {
  const key = 'mealio-theme';
  const modes = ['light','dark'];
  let preference = matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  try {
    const saved = localStorage.getItem(key);
    if (modes.includes(saved)) preference = saved;
    // Migrate the former automatic preference to its currently resolved theme.
    localStorage.setItem(key, preference);
  } catch (_) {}
  function apply() {
    document.documentElement.dataset.theme = preference;
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', preference === 'dark' ? '#39342f' : '#f3efe8');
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
  apply();
})();
