// Startvyn: sessionerna på den här enheten, ny session och inläsning av exportfil.

import { el, lamnaUt, meddela, val, valjFil } from './dom.js';
import { filnamn, tillExport, tolkaExport } from './export.js';
import * as lagring from './lagring.js';
import { aktiva, nySession } from './modell.js';
import { slaIhop } from './import.js';
import { T } from './texter.js';

const LAGEN = [['live', T.live], ['efterhand', T.efterhand]];

export async function visaStart(rot, { schema, oppna, appVersion }) {
  // Pekskärm: troligen taggaren vid planen. Annars dator vid videon.
  const forval = matchMedia('(pointer: coarse)').matches ? 'live' : 'efterhand';
  const lageVal = val(LAGEN, forval, { id: 'ny-lage', name: 'lage' });
  const idag = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  const formular = el('form', {
    class: 'ny falt', id: 'ny-session',
    onsubmit: async (e) => {
      e.preventDefault();
      const f = new FormData(e.target);
      const session = nySession({
        lage: f.get('lage'), schema,
        match: {
          datum: f.get('datum'), motstandare: f.get('motstandare').trim(),
          profixio: Number(f.get('profixio')) || null, vi: f.get('vi'),
        },
      });
      await lagring.spara(session);
      lagring.bevaraData();
      oppna(session.id);
    },
  },
    el('h2', { text: T.ny }),
    el('label', {}, T.lage, lageVal),
    el('label', {}, T.datum, el('input', { type: 'date', name: 'datum', value: idag, required: true })),
    el('label', {}, T.motstandare, el('input', { name: 'motstandare', maxlength: 100, autocomplete: 'off' })),
    el('label', {}, T.profixio, el('input', { name: 'profixio', inputmode: 'numeric', pattern: '[0-9]*', maxlength: 12, autocomplete: 'off' })),
    el('label', {}, T.viAr, val([['hemma', T.hemma], ['borta', T.borta]], 'hemma', { name: 'vi' })),
    el('button', { type: 'submit', class: 'primar stor', text: T.skapa }));

  const lista = el('ul', { class: 'sessioner', id: 'sessioner' });

  async function ritaLista() {
    const alla = await lagring.lista();
    lista.replaceChildren(...alla.map((s) => el('li', { 'data-id': s.id },
      el('div', {},
        el('strong', { text: `${s.match.datum} ${s.match.motstandare}`.trim() }),
        el('span', { class: 'meta', text: `${s.lage === 'live' ? T.live : T.efterhand} · ${aktiva(s).length} taggar` })),
      el('div', { class: 'knapprad' },
        el('button', { class: 'primar', text: T.oppna, onclick: () => oppna(s.id) }),
        el('button', {
          text: T.exportJson,
          onclick: () => lamnaUt(filnamn(s, 'json'), JSON.stringify(tillExport(s, { appVersion }), null, 1), 'application/json'),
        }),
        el('button', {
          class: 'fara', text: T.radera,
          onclick: async () => { if (confirm(T.bekraftaRadera)) { await lagring.radera(s.id); await ritaLista(); } },
        })))));
    if (!alla.length) lista.append(el('li', { class: 'tom', text: T.ingaSessioner }));
  }

  async function importera() {
    const fil = await valjFil('.json,application/json', 'sessionsfil');
    if (!fil) return;
    try {
      const inlast = tolkaExport(await fil.text());
      const finns = await lagring.hamta(inlast.id);
      if (finns) {
        meddela(T.inlast(slaIhop(finns, schema, inlast.taggar, { slag: 'taggar', session: inlast.id, lage: inlast.lage })));
        await lagring.spara(finns);
      } else {
        await lagring.spara(inlast);
      }
      await ritaLista();
    } catch (fel) {
      meddela(fel.message, true);
    }
  }

  rot.replaceChildren(
    el('header', { class: 'topp' }, el('h1', { text: T.appnamn }), el('span', { class: 'version', text: appVersion })),
    el('main', { class: 'start' },
      el('section', {}, formular),
      el('section', {},
        el('h2', { text: T.sessioner }), lista,
        el('button', { id: 'importera-session', text: T.importeraSession, onclick: importera }),
        el('p', { class: 'meta', text: T.integritet }))));
  await ritaLista();
  return () => {};
}
