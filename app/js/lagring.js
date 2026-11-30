// Sessionerna sparas löpande i IndexedDB. Inget lämnar enheten utan export.

const DATABAS = 'handboll-taggar';
const LAGER = 'sessioner';
let oppen = null;

function databas() {
  oppen ??= new Promise((ok, nej) => {
    const f = indexedDB.open(DATABAS, 1);
    f.onupgradeneeded = () => f.result.createObjectStore(LAGER, { keyPath: 'id' });
    f.onsuccess = () => {
      f.result.onversionchange = () => { f.result.close(); oppen = null; };
      ok(f.result);
    };
    f.onerror = () => { oppen = null; nej(f.error); };
  });
  return oppen;
}

async function transaktion(lage, gor) {
  const db = await databas();
  return new Promise((ok, nej) => {
    const t = db.transaction(LAGER, lage, { durability: 'strict' });
    const f = gor(t.objectStore(LAGER));
    t.oncomplete = () => ok(f.result);
    t.onerror = t.onabort = () => nej(t.error);
  });
}

export const spara = (session) => transaktion('readwrite', (l) => l.put(session));
export const hamta = (id) => transaktion('readonly', (l) => l.get(id));
export const radera = (id) => transaktion('readwrite', (l) => l.delete(id));
export async function lista() {
  const alla = await transaktion('readonly', (l) => l.getAll());
  return alla.sort((a, b) => String(b.andrad).localeCompare(String(a.andrad)));
}

/** Ber webbläsaren att inte rensa lagringen när utrymmet tryter. */
export async function bevaraData() {
  try { return await navigator.storage?.persist?.(); } catch { return false; }
}
