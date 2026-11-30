// Startpunkt: läser kodschemat, väljer vy efter adressen och sköter uppdateringar.

import { el, meddela } from './dom.js';
import { visaEfterhand } from './efterhand.js';
import * as lagring from './lagring.js';
import { visaLive } from './live.js';
import { tolkaSchema } from './schema.js';
import { visaStart } from './start.js';
import { T } from './texter.js';
import { APPVERSION } from './version.js';

const rot = document.querySelector('#app');
const VYER = { efterhand: visaEfterhand, live: visaLive };
let stada = null;
let ko = Promise.resolve();

async function visa(schema) {
  stada?.();
  stada = null;
  const id = /^#\/s\/([\w-]+)$/.exec(location.hash)?.[1];
  const session = id ? await lagring.hamta(id) : null;
  const gemensamt = { schema, appVersion: APPVERSION };
  document.body.dataset.vy = session?.lage || 'start';
  if (session && VYER[session.lage]) {
    stada = VYER[session.lage](rot, {
      ...gemensamt, session, spara: lagring.spara, tillbaka: () => { location.hash = ''; },
    });
  } else {
    stada = await visaStart(rot, { ...gemensamt, oppna: (x) => { location.hash = `#/s/${x}`; } });
  }
}

function registreraOffline() {
  if (!('serviceWorker' in navigator)) return;
  const hadeTidigare = Boolean(navigator.serviceWorker.controller);
  navigator.serviceWorker.register('./sw.js').then((reg) => {
    // En ny version tas i bruk först när användaren väljer det, aldrig mitt i en match.
    const erbjud = (arbetare) => {
      if (!arbetare || !navigator.serviceWorker.controller || document.querySelector('.uppdatering')) return;
      document.body.append(el('div', { class: 'uppdatering' }, T.nyVersion,
        el('button', { text: T.laddaOm, onclick: () => arbetare.postMessage('aktivera') })));
    };
    erbjud(reg.waiting);
    reg.addEventListener('updatefound', () => {
      const ny = reg.installing;
      ny.addEventListener('statechange', () => { if (ny.state === 'installed') erbjud(ny); });
    });
  }).catch((fel) => console.warn('Offlineläget kunde inte aktiveras', fel));
  navigator.serviceWorker.addEventListener('controllerchange', () => { if (hadeTidigare) location.reload(); });
}

async function starta() {
  registreraOffline();
  const svar = await fetch('./kodschema.json');
  if (!svar.ok) throw new Error(`Kodschemat kunde inte läsas (${svar.status})`);
  const schema = tolkaSchema(await svar.json());
  const byt = () => { ko = ko.then(() => visa(schema)).catch((fel) => meddela(fel.message, true)); };
  window.addEventListener('hashchange', byt);
  byt();
}

starta().catch((fel) => {
  rot.replaceChildren(el('p', { class: 'startfel', text: fel.message }));
});
