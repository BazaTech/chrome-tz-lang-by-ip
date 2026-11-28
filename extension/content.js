// content.js — изолированный мир, document_start, каждая рамка.
// Сам ничего не подменяет: просит service worker проколоть MAIN-мир
// через chrome.scripting (это не блокируется CSP страницы).

(async () => {
  try {
    const { st } = await chrome.storage.local.get('st');
    if (!st || !st.enabled || !st.profile) return;
    chrome.runtime.sendMessage({ type: 'inject' }).catch(() => {});
  } catch (e) {
    /* ignore */
  }
})();
