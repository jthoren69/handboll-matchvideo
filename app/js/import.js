// Läser verktygets arbetsprotokoll (…_protokoll.csv) och slår ihop taggar. Ren logik.

import { tomTagg, uppdateraLag } from './modell.js';

export function tolkaCsv(text, skiljetecken = ';') {
  const rader = [];
  let rad = [];
  let cell = '';
  let citat = false;
  const s = text.replace(/^\uFEFF/, '');
  for (let i = 0; i < s.length; i += 1) {
    const c = s[i];
    if (citat) {
      if (c === '"' && s[i + 1] === '"') { cell += '"'; i += 1; } else if (c === '"') citat = false; else cell += c;
    } else if (c === '"' && cell === '') citat = true;
    else if (c === skiljetecken) { rad.push(cell); cell = ''; } else if (c === '\n') {
      rad.push(cell); rader.push(rad); rad = []; cell = '';
    } else if (c !== '\r') cell += c;
  }
  if (cell !== '' || rad.length) { rad.push(cell); rader.push(rad); }
  return rader;
}

export function sekunder(tidtext) {
  const m = /^(\d+):(\d{2}):(\d{2}(?:\.\d+)?)$/.exec(tidtext || '');
  return m ? Number(m[1]) * 3600 + Number(m[2]) * 60 + Number(m[3]) : null;
}

// Verktygets egna synkkommentarer (matchvideo/synk.py). Allt annat i kommentarsfältet kan vara
// fri text ur protokollet och kastas, eftersom den kan innehålla namn.
const SYNKKOMMENTARER = [
  [/^ingen synk för halvleken$/, true],
  [/^klockvärdet syns inte på tavlan$/, true],
  [/^klockvärdet saknas på tavlan$/, true],
  [/^klockan hoppade på tavlan$/, true],
  [/^klockan visade tiden två gånger, första tillfället valt$/, true],
  [/^ställningen syns inte på tavlan$/, true],
  [/^AVVIKELSE: tavlans ställning [+-]?\d+ s mot protokollets tid \(normalt [+-]?\d+ s\)$/, true],
  [/^protokollets tid verkar för sen, utgick från ställningsbytet$/, false],
  [/^inget tydligt jubel, tid från klockan$/, false],
  [/^tid från publikljudet$/, false],
  [/^manuell referens$/, false],
];

export function tolkaKommentar(kommentar) {
  const delar = [];
  let flaggad = false;
  for (const del of String(kommentar || '').split('; ')) {
    const traff = SYNKKOMMENTARER.find(([m]) => m.test(del));
    if (traff) {
      delar.push(del);
      flaggad = flaggad || traff[1];
    }
  }
  return { orsak: delar.join('; '), flaggad };
}

const TYPER = {
  'Mål': 'mal', '7-m mål': '7m_mal', 'Tilldömd 7-m': '7m', '7-m miss': '7m_miss', 'Utvisning': 'utvisning',
  'Rött kort': 'rodkort', 'Varning': 'varning', 'Time-out': 'timeout',
};
export function emptyp(namn) {
  if (TYPER[namn]) return TYPER[namn];
  return /halvlek|matchen/i.test(namn) ? 'period' : 'ovrigt';
}
const KRAVDA = ['handelse_id', 'halvlek', 'matchtid', 'lag', 'handelse', 'trojnummer', 'stallning',
  'videotid_original', 'videotid_klippt', 'kommentar'];

export function tolkaProtokoll(text) {
  const [huvud, ...data] = tolkaCsv(text);
  const saknas = KRAVDA.filter((k) => !huvud?.includes(k));
  if (saknas.length) throw new Error(`Filen är inget arbetsprotokoll (saknar ${saknas.join(', ')})`);
  const rader = data.filter((r) => r.length >= huvud.length - 1 && r.some(Boolean)).map((r) => {
    const v = (namn) => r[huvud.indexOf(namn)] ?? '';
    const { orsak, flaggad } = tolkaKommentar(v('kommentar'));
    const original = sekunder(v('videotid_original'));
    return {
      handelse_id: Number(v('handelse_id')),
      halvlek: Number(v('halvlek')),
      matchtid: v('matchtid'),
      klockslag: huvud.includes('klockslag') ? v('klockslag') : '',
      lag: v('lag'),
      handelse: v('handelse'),
      typ: emptyp(v('handelse')),
      trojnummer: /^\d{1,3}$/.test(v('trojnummer')) ? v('trojnummer') : '',
      stallning: v('stallning'),
      videotid_original: original,
      videotid_klippt: sekunder(v('videotid_klippt')),
      justerad: v('justerad') === 'ja',
      orsak,
      flaggad: flaggad || original === null,
    };
  });
  const lag = [...new Set(rader.map((r) => r.lag).filter(Boolean))];
  return { rader, lag, hemma: hemmalag(rader) };
}

/** Hemmalaget är det lag vars mål höjer den första siffran i ställningen. */
function hemmalag(rader) {
  const roster = new Map();
  let forra = [0, 0];
  const iOrdning = [...rader].sort((a, b) => a.halvlek - b.halvlek || a.matchtid.localeCompare(b.matchtid));
  for (const r of iOrdning) {
    if (!['mal', '7m_mal'].includes(r.typ) || !r.lag) continue;
    const nu = r.stallning.split('-').map(Number);
    const hemma = nu[0] === forra[0] + 1 && nu[1] === forra[1];
    const borta = nu[1] === forra[1] + 1 && nu[0] === forra[0];
    if (hemma || borta) roster.set(r.lag, (roster.get(r.lag) || 0) + (hemma ? 1 : -1));
    forra = nu;
  }
  const bast = [...roster].sort((a, b) => b[1] - a[1])[0];
  return bast && bast[1] > 0 ? bast[0] : null;
}

const VISADE = ['mal', '7m_mal', '7m', '7m_miss', 'utvisning', 'rodkort', 'varning', 'timeout', 'period'];

/** Protokollets händelser som taggar. Flaggade händelser tas alltid med. */
export function empTaggar(protokoll, { videotyp, viLag, nu = Date.now() }) {
  return protokoll.rader.filter((r) => VISADE.includes(r.typ) || r.flaggad).map((r) => tomTagg({
    id: `emp-${r.handelse_id}`,
    kod: `emp_${r.typ}`,
    grupp: 'emp',
    kalla: 'emp',
    lag: r.lag ? (r.lag === viLag ? 'vi' : 'mot') : null,
    start: videotyp === 'original' ? r.videotid_original : r.videotid_klippt,
    klockslag: r.klockslag && !Number.isNaN(Date.parse(r.klockslag)) ? r.klockslag : null,
    zon: ['7m', '7m_mal', '7m_miss'].includes(r.typ) ? '7m' : null,
    emp: {
      handelse_id: r.handelse_id, halvlek: r.halvlek, matchtid: r.matchtid, typ: r.typ,
      handelse: r.handelse, trojnummer: r.trojnummer, stallning: r.stallning,
      videotid_original: r.videotid_original, videotid_klippt: r.videotid_klippt, justerad: r.justerad,
    },
    kontroll: r.flaggad ? { flaggad: true, orsak: r.orsak || 'ingen videotid', status: 'oklar' } : null,
    skapad: new Date(nu).toISOString(),
  }));
}

/** Verktygets klippta filer slutar på _klippt eller _paket. Allt annat räknas som originalfil. */
export const videotypUrNamn = (filnamn) => (/_(klippt|paket)\.\w+$/.test(filnamn) ? 'klippt' : 'original');

/**
 * Översätter en videotid mellan originalfil och klippt fil med hjälp av protokollets tidspar.
 * Närmaste händelse avgör vilken del av klippet tiden hör till. null om par saknas.
 */
export function oversattTid(t, fran, till, taggar) {
  if (t === null || fran === till) return t;
  const falt = { original: 'videotid_original', klippt: 'videotid_klippt' };
  let bast = null;
  for (const x of taggar) {
    const a = x.emp?.[falt[fran]];
    const b = x.emp?.[falt[till]];
    if (Number.isFinite(a) && Number.isFinite(b) && (!bast || Math.abs(a - t) < bast.avstand)) {
      bast = { avstand: Math.abs(a - t), skillnad: b - a };
    }
  }
  return bast ? Math.max(t + bast.skillnad, 0) : null;
}

const INNEHALL = (t) => JSON.stringify({ ...t, skapad: null, andrad: null });

/**
 * Slår ihop inkommande taggar med sessionens, per tagg-id. Senast ändrad vinner, och en
 * ändring i appen skrivs aldrig över av en oändrad rad. Ger antal nya, uppdaterade och oförändrade.
 */
export function slaIhop(session, schema, inkommande, kalla, nu = Date.now()) {
  const antal = { nya: 0, uppdaterade: 0, oforandrade: 0 };
  const index = new Map(session.taggar.map((t, i) => [t.id, i]));
  for (const ny of inkommande) {
    const i = index.get(ny.id);
    if (i === undefined) {
      index.set(ny.id, session.taggar.push(structuredClone(ny)) - 1);
      antal.nya += 1;
      continue;
    }
    const gammal = session.taggar[i];
    const nyare = (ny.andrad || '') > (gammal.andrad || '');
    const baraOm = !ny.andrad && !gammal.andrad;
    if ((nyare || baraOm) && INNEHALL(ny) !== INNEHALL(gammal)) {
      session.taggar[i] = structuredClone(ny);
      antal.uppdaterade += 1;
    } else antal.oforandrade += 1;
  }
  if (antal.nya || antal.uppdaterade) {
    session.logg.push({
      nr: (session.logg.at(-1)?.nr || 0) + 1, tid: new Date(nu).toISOString(), atgard: 'importera',
      tagg: null, fore: null, efter: null, kalla, antal,
    });
    session.andrad = new Date(nu).toISOString();
    uppdateraLag(session, schema);
  }
  return antal;
}
