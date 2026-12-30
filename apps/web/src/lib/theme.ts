export const THEME_STORAGE_KEY = "intelliarchive.theme";

// Runs before first paint. Only this app's theme preference is read from storage.
export const themeInitializationScript = `(() => {
  let preference;
  try { preference = localStorage.getItem(${JSON.stringify(THEME_STORAGE_KEY)}); } catch {}
  const theme = preference === 'light' || preference === 'dark'
    ? preference : window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  document.documentElement.dataset.theme = theme;
})();`;
