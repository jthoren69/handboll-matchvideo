// Liveläget (kravspec kapitel 5): mobilvy för en person vid sidlinjen.

import { el, lamnaUt, meddela } from './dom.js';
import { hallSkarmenTand, vibrera } from './enhet.js';
import { filnamn, tillCsv, tillExport } from './export.js';
import { matKlockan } from './klocka.js';
import * as modell from './modell.js';
import { T } from './texter.js';
import { taggfarg, taggnamn } from './tidslinje.js';

const DUBBELTRYCK_MS = 700; // samma knapp två gånger så tätt räknas som ett tryck
const SPARR_MS = 400; // efter att en ruta försvunnit av sig själv ignoreras tryck på utfallen
const OMMATNING_MS = 60 * 60 * 1000;

export const klocktext = (ms) => new Date(ms).toLocaleTimeString('sv-SE');
export const varaktighet = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;

export function visaLive(rot, { session, schema, spara, tillbaka, appVersion }) {
  // Den monotona klockan (performance.now) gäller bara inom en sidladdning.
  const segment = { id: modell.nyttId(), start: new Date(performance.timeOrigin).toISOString() };
  let anfall = [];
  let senaste = { kod: null, mono: -Infinity };
  let sparrTill = 0;
  let rutTimer = null;
  let visaAlla = false;
  let stangd = false;

  // ---------- element ----------
  const chip = (id, text) => el('span', { class: 'chip', id, text });
  const sparstatus = chip('sparstatus', T.sparat);
  const skarm = chip('skarmstatus', '');
  const offline = chip('offlinestatus', '');
  const klocka = chip('klockstatus', '');
  const fastext = el('span', { class: 'fastext', id: 'fastext' });
  const fastid = el('span', { class: 'fastid', id: 'fastid' });
  const banner = el('div', { class: 'banner', role: 'status' }, fastext, fastid);
  const knapp = (k) => el('button', {
    type: 'button', class: 'stortryck', 'data-kod': k.id, style: `--farg:${k.farg}`, text: k.namn,
    onclick: () => tryck(k.id),
  });
  const faser = el('div', { class: 'livefaser' }, schema.iGrupp('fas').map(knapp));
  const ruta = el('div', { class: 'valruta', id: 'valruta', hidden: true });
  const utfall = el('div', { class: 'liveutfall' }, schema.iGrupp('utfall').map(knapp), ruta);
  const ovriga = el('div', { class: 'liveovrigt' }, schema.iGrupp('ovrigt').map(knapp));
  const angraKnapp = el('button', { type: 'button', class: 'stortryck angra', id: 'angra', text: T.angraSenaste, onclick: angra });
  const lista = el('ul', { class: 'senaste', id: 'senaste' });
  const allaKnapp = el('button', {
    type: 'button', id: 'visa-alla', onclick: () => { visaAlla = !visaAlla; ritaLista(); },
  });
  const redigera = el('dialog', { class: 'redigeraruta', id: 'redigeraruta' });

  rot.replaceChildren(
    el('header', { class: 'livetopp' },
      el('button', { type: 'button', text: '←', title: T.tillbaka, 'aria-label': T.tillbaka, onclick: tillbaka }),
      el('h1', { text: `${session.match.motstandare || session.match.datum}` }),
      el('div', { class: 'chips' }, sparstatus, skarm, offline, klocka)),
    el('main', { class: 'live' },
      el('div', { class: 'spel' }, banner, faser, utfall, ovriga, angraKnapp),
      el('section', { class: 'historik' },
        el('h2', { text: T.senasteTaggar }), lista, allaKnapp,
        el('div', { class: 'knapprad export' },
          el('button', { type: 'button', id: 'export-json', class: 'primar stor', text: T.exportJson, onclick: () => exportera('json') }),
          el('button', { type: 'button', id: 'export-csv', class: 'stor', text: T.exportCsv, onclick: () => exportera('csv') })))),
    redigera);

  // ---------- lagring ----------
  let sparnr = 0;
  async function sparaNu() {
    const nr = ++sparnr;
    sparstatus.textContent = T.sparar;
    sparstatus.classList.remove('fel');
    try {
      await spara(session);
      if (nr === sparnr) sparstatus.textContent = T.sparat;
    } catch (fel) {
      sparstatus.textContent = T.sparfel;
      sparstatus.classList.add('fel');
      meddela(`${T.sparfel}: ${fel.message || fel}`, true);
    }
  }
  const andrat = () => { sparaNu(); rita(); };

  // ---------- taggning ----------
  function tryck(kodId) {
    const kod = schema.kod(kodId);
    const mono = performance.now();
    if (senaste.kod === kodId && mono - senaste.mono < DUBBELTRYCK_MS) return;
    if (kod.grupp === 'utfall' && mono < sparrTill) return;
    senaste = { kod: kodId, mono };
    const nu = Date.now();
    if (!session.segment.some((s) => s.id === segment.id)) session.segment.push(segment);
    const tagg = modell.laggTill(session, schema, {
      kod: kodId, klockslag: new Date(nu).toISOString(), mono_ms: Math.round(mono * 10) / 10, segment: segment.id,
    }, nu);
    vibrera();
    blinka(kodId);
    stangRuta();
    andrat();
    if (kod.grupp === 'utfall' && !tagg.lag) fragaLag(tagg.id);
    else if (kod.zon) fragaZon(tagg.id);
  }

  function blinka(kodId) {
    const k = rot.querySelector(`.stortryck[data-kod="${kodId}"]`);
    if (!k) return;
    k.classList.remove('blink');
    void k.offsetWidth; // startar om animationen
    k.classList.add('blink');
  }

  function stangRuta({ avSigSjalv = false } = {}) {
    clearTimeout(rutTimer);
    ruta.hidden = true;
    ruta.replaceChildren();
    if (avSigSjalv) sparrTill = performance.now() + SPARR_MS;
  }

  function visaRuta(rubrik, knappar, sekunder) {
    clearTimeout(rutTimer);
    ruta.replaceChildren(
      el('div', { class: 'valrubrik' }, el('strong', { text: rubrik }),
        el('span', { class: 'nedrakning', style: `animation-duration:${sekunder}s` })),
      el('div', { class: 'valknappar' }, knappar,
        el('button', { type: 'button', class: 'stortryck hoppa', text: T.hoppaOver, onclick: () => stangRuta() })));
    ruta.hidden = false;
    rutTimer = setTimeout(() => stangRuta({ avSigSjalv: true }), sekunder * 1000);
  }

  function satt(id, andringar) {
    modell.andra(session, schema, id, andringar);
    vibrera(20);
    andrat();
  }

  function fragaZon(id) {
    visaRuta(`${T.zon}: ${taggnamn(modell.hitta(session, id), schema)}`, schema.zoner.map((z) => el('button', {
      type: 'button', class: 'stortryck zon', 'data-zon': z.id, text: z.namn,
      onclick: () => { stangRuta(); satt(id, { zon: z.id }); },
    })), schema.zonvisning_s);
  }

  function fragaLag(id) {
    visaRuta(T.vemsAnfall, ['vi', 'mot'].map((lag) => el('button', {
      type: 'button', class: `stortryck lag-${lag}`, 'data-lag': lag, text: T[lag],
      onclick: () => {
        stangRuta();
        satt(id, { lag, lag_manuell: true });
        if (schema.kod(modell.hitta(session, id).kod).zon) fragaZon(id);
      },
    })), schema.zonvisning_s * 3);
  }

  function angra() {
    stangRuta();
    const t = modell.angraSenasteTagg(session, schema);
    if (!t) { meddela(T.angratInget); return; }
    senaste = { kod: null, mono: -Infinity };
    vibrera([30, 70, 30]);
    meddela(`${T.angrade}: ${taggnamn(t, schema)}`);
    andrat();
  }

  // ---------- ändra tidigare taggar (F4, F10) ----------
  function oppnaRedigering(id) {
    const t = modell.hitta(session, id);
    if (!t || t.borttagen) { redigera.close(); return; }
    const kod = schema.kod(t.kod);
    const val = (rubrik, alternativ, valt, vid) => el('fieldset', {}, el('legend', { text: rubrik }),
      el('div', { class: 'valknappar' }, alternativ.map(([v, namn]) => el('button', {
        type: 'button', class: v === valt ? 'valdknapp' : '', 'data-val': v ?? '', text: namn,
        'aria-pressed': String(v === valt),
        onclick: () => { satt(id, vid(v)); oppnaRedigering(id); },
      }))));
    const grupp = kod?.grupp;
    redigera.replaceChildren(
      el('h2', { text: `${klocktext(Date.parse(t.klockslag))} ${taggnamn(t, schema)}` }),
      grupp && val(T.kod, schema.iGrupp(grupp).map((k) => [k.id, k.namn]), t.kod, (v) => ({ kod: v })),
      grupp === 'utfall' && val(T.lag, [['vi', T.vi], ['mot', T.mot]], t.lag, (v) => ({ lag: v, lag_manuell: true })),
      kod?.zon && val(T.zon, [...schema.zoner.map((z) => [z.id, z.namn]), [null, T.ingenZon]], t.zon, (v) => ({ zon: v })),
      grupp === 'ovrigt' && el('label', { class: 'textfalt' }, T.text, el('input', {
        id: 'live-text', value: t.text, placeholder: T.exempelText, maxlength: 2000, autocomplete: 'off',
        onchange: (e) => satt(id, { text: e.target.value.trim() }),
      })),
      el('div', { class: 'knapprad' },
        el('button', {
          type: 'button', class: 'fara stor', id: 'live-ta-bort', text: T.taBortKort,
          onclick: () => { modell.taBort(session, schema, id); vibrera([30, 70, 30]); redigera.close(); andrat(); },
        }),
        el('button', { type: 'button', class: 'primar stor', id: 'live-klar', text: T.klar, onclick: () => redigera.close() })));
    if (!redigera.open) redigera.showModal();
  }

  async function exportera(format) {
    const innehall = format === 'json'
      ? JSON.stringify(tillExport(session, { appVersion }), null, 1)
      : tillCsv(session, schema);
    await lamnaUt(filnamn(session, format), innehall, format === 'json' ? 'application/json' : 'text/csv');
  }

  // ---------- ritning ----------
  function ritaBanner() {
    const sista = anfall.at(-1);
    const a = sista?.avslut === 'pagar' ? sista : null;
    banner.className = `banner ${a?.lag || 'stopp'}`;
    const text = a ? schema.kod(`anfall_${a.lag}`)?.namn || T.anfall : T.stopp;
    if (fastext.textContent !== text) fastext.textContent = text;
    fastid.textContent = a && a.start !== null ? varaktighet(Math.max(Date.now() / 1000 - a.start, 0)) : '';
    const aktivFas = a ? `anfall_${a.lag}` : (session.taggar.some((t) => !t.borttagen) ? 'stopp' : '');
    for (const k of faser.children) k.classList.toggle('aktiv', k.dataset.kod === aktivFas);
  }

  function ritaLista() {
    const alla = modell.sorterade(session.taggar, 'klockslag').reverse();
    const visade = visaAlla ? alla : alla.slice(0, schema.andra_senaste);
    lista.replaceChildren(...visade.map((t) => el('li', {}, el('button', {
      type: 'button', 'data-id': t.id, class: 'rad', style: `--farg:${taggfarg(t, schema)}`,
      onclick: () => oppnaRedigering(t.id),
    },
      el('span', { class: 'tid', text: klocktext(Date.parse(t.klockslag)) }),
      el('span', { class: 'namn', text: taggnamn(t, schema) }),
      el('span', { class: 'lag', text: t.grupp === 'utfall' ? T[t.lag] || '?' : '' }),
      el('span', { class: 'zon', text: t.zon ? schema.zon(t.zon)?.namn || t.zon : '' }),
      t.text && el('span', { class: 'anteckning', text: t.text })))));
    if (!visade.length) lista.append(el('li', { class: 'tom', text: T.ingaTaggar }));
    allaKnapp.hidden = alla.length <= schema.andra_senaste;
    allaKnapp.textContent = visaAlla ? T.visaFarre : `${T.visaAlla} (${alla.length})`;
  }

  function rita() {
    anfall = modell.harledAnfall(session.taggar, schema, 'klockslag').anfall;
    angraKnapp.disabled = !modell.aktiva(session).length;
    ritaBanner();
    ritaLista();
  }

  // ---------- telefonen ----------
  const vaken = hallSkarmenTand((tand) => {
    skarm.textContent = tand ? T.skarmTand : T.skarmSlacks;
    skarm.className = `chip ${tand ? 'bra' : 'varning'}`;
  });
  const vidTryck = () => vaken.forsok();
  rot.addEventListener('pointerdown', vidTryck);

  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.ready.then(() => {
      offline.textContent = T.offlineKlar;
      offline.className = 'chip bra';
    });
  }

  function visaKlocka() {
    const k = session.klocka;
    klocka.textContent = k ? T.klockavvikelse(k.avvikelse_ms, k.osakerhet_ms) : T.ingenKlockreferens;
  }
  async function stamKlockan() {
    if (session.klocka && Date.now() - Date.parse(session.klocka.matt) < OMMATNING_MS) return;
    const matning = await matKlockan();
    if (!matning || stangd) return;
    // En tidigare, snävare mätning behålls så länge den nya bekräftar den.
    const gammal = session.klocka;
    const bekraftar = gammal && Math.abs(gammal.avvikelse_ms - matning.avvikelse_ms) <= gammal.osakerhet_ms + matning.osakerhet_ms;
    session.klocka = bekraftar && gammal.osakerhet_ms < matning.osakerhet_ms ? { ...gammal, matt: matning.matt } : matning;
    sparaNu();
    visaKlocka();
  }
  visaKlocka();
  stamKlockan();
  window.addEventListener('online', stamKlockan);

  const timer = setInterval(ritaBanner, 250);
  rita();

  return () => {
    stangd = true;
    clearInterval(timer);
    clearTimeout(rutTimer);
    window.removeEventListener('online', stamKlockan);
    rot.removeEventListener('pointerdown', vidTryck);
    vaken.slapp();
    if (redigera.open) redigera.close();
  };
}
