// Tidslinjen: en översikt över hela videon och en förstorad remsa kring nuvarande tid.

import { el } from './dom.js';
import { tidtext } from './export.js';
import { T } from './texter.js';

const SPAR = ['anfall', 'utfall', 'ovrigt', 'emp'];
const PIXEL_PER_SEKUND = 10;

export const taggnamn = (t, schema) => {
  if (t.emp) return [t.emp.handelse, t.emp.trojnummer && `nr ${t.emp.trojnummer}`].filter(Boolean).join(' ');
  return schema.kod(t.kod)?.namn || t.kod;
};

export const taggfarg = (t, schema) => schema.kod(t.kod)?.farg || '#8892a0';

export function skapaTidslinje({ schema, onValj, onSok }) {
  let langd = 1;
  const markorO = el('div', { class: 'spelhuvud' });
  const oversikt = el('div', { class: 'tidslinje oversikt', id: 'oversikt' });
  const remsa = el('div', { class: 'remsa' });
  const detalj = el('div', { class: 'tidslinje detalj', id: 'detalj' }, remsa, el('div', { class: 'spelhuvud mitt' }));
  const element = el('div', { class: 'tidslinjer' },
    el('div', { class: 'sparnamn' }, SPAR.map((s) => el('span', { text: T.tidslinje[s] }))),
    el('div', { class: 'spaltning' }, oversikt, detalj));
  let nuTid = 0;

  const klickTid = (e, ruta, tidVid) => {
    if (e.target.closest('button')) return;
    const b = ruta.getBoundingClientRect();
    onSok(Math.min(Math.max(tidVid(e.clientX - b.left, b.width), 0), langd));
  };
  oversikt.addEventListener('click', (e) => klickTid(e, oversikt, (x, b) => (x / b) * langd));
  detalj.addEventListener('click', (e) => klickTid(e, detalj, (x, b) => nuTid + (x - b / 2) / PIXEL_PER_SEKUND));

  function innehall(taggar, anfall, vald, enhet) {
    const rader = new Map(SPAR.map((s) => [s, el('div', { class: `spar spar-${s}` })]));
    for (const a of anfall) {
      const fran = a.start ?? a.slut - 3;
      const till = a.slut ?? langd;
      rader.get('anfall').append(el('div', {
        class: `anfall ${a.lag || 'okant'}${a.avslut === 'fasbyte' && !a.sjumeter ? ' utanutfall' : ''}`,
        style: `left:${enhet(fran)};width:${enhet(Math.max(till - fran, 0.5))}`,
        title: `${a.lag === 'vi' ? T.vi : T.mot} ${tidtext(fran, 0)}–${a.slut === null ? '' : tidtext(till, 0)}`,
      }));
    }
    for (const t of taggar) {
      if (t.start === null || t.grupp === 'fas') continue;
      const spar = t.grupp === 'emp' ? 'emp' : t.grupp === 'utfall' ? 'utfall' : 'ovrigt';
      const flagga = t.kontroll?.flaggad ? ` flaggad ${t.kontroll.status}` : '';
      rader.get(spar).append(el('button', {
        type: 'button', tabindex: -1, 'data-id': t.id,
        class: `markor${flagga}${t.id === vald ? ' vald' : ''}`,
        style: `left:${enhet(t.start)};--farg:${taggfarg(t, schema)}`
          + (t.slut > t.start ? `;width:${enhet(t.slut - t.start)}` : ''),
        title: `${tidtext(t.start)} ${taggnamn(t, schema)}${t.text ? ` – ${t.text}` : ''}`,
        onclick: () => onValj(t.id),
      }));
    }
    // Fasbyten visas som streck i anfallsspåret, så att de går att välja och flytta.
    for (const t of taggar) {
      if (t.start === null || t.grupp !== 'fas') continue;
      rader.get('anfall').append(el('button', {
        type: 'button', tabindex: -1, 'data-id': t.id, class: `markor fas${t.id === vald ? ' vald' : ''}`,
        style: `left:${enhet(t.start)};--farg:${taggfarg(t, schema)}`,
        title: `${tidtext(t.start)} ${taggnamn(t, schema)}`, onclick: () => onValj(t.id),
      }));
    }
    return [...rader.values()];
  }

  function flytta(t) {
    nuTid = t;
    markorO.style.left = `${(t / langd) * 100}%`;
    remsa.style.transform = `translateX(${detalj.clientWidth / 2 - t * PIXEL_PER_SEKUND}px)`;
  }

  function uppdatera({ taggar, anfall, langd: ny, vald }) {
    langd = Math.max(ny || 0, ...taggar.map((t) => t.start || 0), 1);
    oversikt.replaceChildren(...innehall(taggar, anfall, vald, (s) => `${(s / langd) * 100}%`), markorO);
    remsa.style.width = `${langd * PIXEL_PER_SEKUND}px`;
    remsa.replaceChildren(...innehall(taggar, anfall, vald, (s) => `${s * PIXEL_PER_SEKUND}px`));
    flytta(nuTid);
  }

  return { element, uppdatera, flytta };
}
