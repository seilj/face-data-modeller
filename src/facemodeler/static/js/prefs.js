// UI preferences. localStorage can throw (site data blocked by policy, some private modes),
// and an exception at module load would leave the page blank, so fall back to memory.
const mem = new Map();

export function getPref(key, fallback = null) {
  try {
    const v = localStorage.getItem(key);
    return v === null ? fallback : v;
  } catch {
    return mem.has(key) ? mem.get(key) : fallback;
  }
}

export function setPref(key, value) {
  mem.set(key, String(value));
  try { localStorage.setItem(key, String(value)); } catch { /* memory only */ }
}
