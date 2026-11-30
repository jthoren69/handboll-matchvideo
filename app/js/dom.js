// Små DOM-hjälpare. All text sätts som text, aldrig som HTML.

export function el(tagg, egenskaper = {}, ...barn) {
  const e = document.createElement(tagg);
  for (const [namn, varde] of Object.entries(egenskaper)) {
    if (varde === undefined || varde === null || varde === false) continue;
    if (namn.startsWith('on')) e.addEventListener(namn.slice(2), varde);
    else if (namn === 'class') e.className = varde;
    else if (namn === 'text') e.textContent = varde;
    else if (namn === 'value') e.value = varde;
    else if (namn === 'checked' || namn === 'selected' || namn === 'disabled') e[namn] = Boolean(varde);
    else e.setAttribute(namn, varde === true ? '' : varde);
  }
  for (const b of barn.flat()) if (b !== null && b !== undefined && b !== false) e.append(b);
  return e;
}

/** Byter innehållet. Villkorade barn som är false, null eller undefined hoppas över. */
export const fyll = (e, ...barn) => e.replaceChildren(...barn.flat().filter((b) => b !== null && b !== undefined && b !== false));

export const val = (alternativ, valt, egenskaper = {}) => el('select', egenskaper,
  alternativ.map(([v, namn]) => el('option', { value: v, selected: v === valt, text: namn })));

let toastTimer = null;
export function meddela(text, fel = false) {
  let ruta = document.querySelector('#meddelande');
  if (!ruta) document.body.append(ruta = el('div', { id: 'meddelande', role: 'status', 'aria-live': 'polite' }));
  ruta.textContent = text;
  ruta.className = fel ? 'fel visa' : 'visa';
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ruta.classList.remove('visa'), fel ? 8000 : 4000);
}

/** Öppnar filväljaren och ger vald fil. */
export function valjFil(accept, id) {
  return new Promise((ok) => {
    document.querySelector(`#${id}`)?.remove();
    const f = el('input', { type: 'file', accept, id, class: 'dold', onchange: () => { ok(f.files[0] || null); f.remove(); } });
    document.body.append(f);
    f.click();
  });
}

/**
 * Lämnar ut en fil: via delningsmenyn på pekskärm, annars som nedladdning.
 * Avbryts delningen händer inget mer.
 */
export async function lamnaUt(filnamn, innehall, typ) {
  const fil = new File([innehall], filnamn, { type: typ });
  if (matchMedia('(pointer: coarse)').matches && navigator.canShare?.({ files: [fil] })) {
    try {
      await navigator.share({ files: [fil] });
      return 'delad';
    } catch (fel) {
      if (fel.name === 'AbortError') return 'avbruten';
    }
  }
  const adress = URL.createObjectURL(fil);
  const lank = el('a', { href: adress, download: filnamn, class: 'dold' });
  document.body.append(lank);
  lank.click();
  lank.remove();
  setTimeout(() => URL.revokeObjectURL(adress), 60000);
  return 'nedladdad';
}

/** Dialog med formulär. Ger true om användaren bekräftar. */
export function dialog(rubrik, innehall, { ok = 'OK', avbryt = 'Avbryt' } = {}) {
  return new Promise((klar) => {
    const d = el('dialog', {},
      el('form', { method: 'dialog' },
        el('h2', { text: rubrik }), innehall,
        el('div', { class: 'knapprad' },
          el('button', { value: 'avbryt', formnovalidate: true, text: avbryt }),
          el('button', { value: 'ok', class: 'primar', text: ok }))));
    d.addEventListener('close', () => { klar(d.returnValue === 'ok'); d.remove(); });
    document.body.append(d);
    d.showModal();
  });
}
