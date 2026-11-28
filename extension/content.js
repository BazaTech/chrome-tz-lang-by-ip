// content.js — изолированный мир, document_start, каждая рамка.
// Сам ничего не подменяет: просит service worker проколоть MAIN-мир
// через chrome.scripting (это не блокируется CSP страницы).

(async () => {
  try {
    const { st } = await chrome.storage.local.get('st');
    if (!st || !st.enabled || !st.profile) return;

    const skip = ['challenges.cloudflare.com', ...((st && st.standdown) || [])];
    const h = String(location.hostname || '').toLowerCase();
    const off = skip.some((d) => {
      const x = String(d).toLowerCase();
      return h === x || h.endsWith('.' + x);
    });
    if (off) return;

    chrome.runtime.sendMessage({ type: 'inject' }).catch(() => {});
  } catch (e) {
    /* ignore */
  }
})();
