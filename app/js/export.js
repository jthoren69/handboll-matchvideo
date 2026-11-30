// Exportformatet (docs/exportformat.md): JSON är rådata, CSV en platt tabell. Ren logik.

import { FORMAT, SCHEMAVERSION, tidsbas, tomTagg, tid, sorterade } from './modell.js';

const ar = (x) => x !== null && typeof x === 'object' && !Array.isArray(x);
const text = (x, max = 500) => (typeof x === 'string' ? x.slice(0, max) : '');
const tal = (x) => (typeof x === 'number' && Number.isFinite(x) ? x : null);

/** Behåller bara kända fält, så att okända uppgifter (t.ex. namn) inte följer med in. */
function plocka(x, falt) {
  if (!ar(x)) return null;
  const ut = {};
  for (const f of falt) if (x[f] !== undefined) ut[f] = x[f];
  return ut;
}

const EMP_FALT = ['handelse_id', 'halvlek', 'matchtid', 'typ', 'handelse', 'trojnummer', 'stallning',
  'videotid_original', 'videotid_klippt', 'justerad'];

export function rensaTagg(x) {
  if (!ar(x) || typeof x.id !== 'string' || typeof x.kod !== 'string') {
    throw new Error('En tagg saknar id eller kod');
  }
  const mall = tomTagg({ id: x.id });
  const t = { ...mall, ...plocka(x, Object.keys(mall)) };
  for (const f of ['start', 'slut', 'mono_ms']) t[f] = tal(t[f]);
  t.text = text(t.text, 2000);
  t.borttagen = t.borttagen === true;
  t.lag = ['vi', 'mot'].includes(t.lag) ? t.lag : null;
  t.klockslag = typeof t.klockslag === 'string' && !Number.isNaN(Date.parse(t.klockslag)) ? t.klockslag : null;
  t.emp = plocka(t.emp, EMP_FALT);
  t.kontroll = plocka(t.kontroll, ['flaggad', 'orsak', 'status']);
  t.ursprung = plocka(t.ursprung, ['session', 'lage']);
  t.vissel = plocka(t.vissel, ['styrka', 'varaktighet_ms', 'frekvens_hz']);
  return t;
}

export function tillExport(session, { appVersion = 'dev', nu = Date.now() } = {}) {
  const { taggar, logg, kodschema, ...uppgifter } = session;
  const bas = tidsbas(session);
  const iOrdning = [...sorterade(taggar, bas), ...taggar.filter((t) => t.borttagen)];
  return structuredClone({
    format: FORMAT,
    schemaversion: SCHEMAVERSION,
    kodschema,
    app: { version: appVersion },
    exporterad: new Date(nu).toISOString(),
    tidsbas: bas,
    session: uppgifter,
    taggar: iOrdning,
    logg,
  });
}

/** Läser en exportfil och ger en session. Kastar Error om filen inte går att använda. */
export function tolkaExport(innehall) {
  let data;
  try {
    data = typeof innehall === 'string' ? JSON.parse(innehall.replace(/^\uFEFF/, '')) : innehall;
  } catch {
    throw new Error('Filen är inte giltig JSON');
  }
  if (!ar(data) || data.format !== FORMAT) throw new Error('Filen är ingen taggexport');
  if (!Number.isInteger(data.schemaversion) || data.schemaversion > SCHEMAVERSION) {
    throw new Error(`Schemaversion ${data.schemaversion} stöds inte av den här versionen av appen`);
  }
  if (!ar(data.session) || typeof data.session.id !== 'string' || !Array.isArray(data.taggar)) {
    throw new Error('Exportfilen saknar session eller taggar');
  }
  const s = data.session;
  const lage = s.lage === 'live' ? 'live' : 'efterhand';
  const match = ar(s.match) ? s.match : {};
  return {
    id: s.id,
    lage,
    skapad: text(s.skapad) || data.exporterad,
    andrad: text(s.andrad) || data.exporterad,
    kodschema: plocka(data.kodschema, ['id', 'version']),
    match: {
      datum: text(match.datum, 10),
      motstandare: text(match.motstandare, 100),
      profixio: tal(match.profixio),
      vi: match.vi === 'borta' ? 'borta' : 'hemma',
    },
    video: plocka(s.video, ['filnamn', 'langd_s', 'storlek', 'typ', 'bildfrekvens']),
    klocka: plocka(s.klocka, ['avvikelse_ms', 'osakerhet_ms', 'kalla', 'matt', 'antal']),
    segment: Array.isArray(s.segment) ? s.segment.map((x) => plocka(x, ['id', 'start', 'enhet'])) : [],
    vissel: ar(s.vissel) ? {
      pa: s.vissel.pa === true,
      kanslighet: text(s.vissel.kanslighet, 10) || 'normal',
      kandidater: (Array.isArray(s.vissel.kandidater) ? s.vissel.kandidater : [])
        .map((x) => plocka(x, ['klockslag', 'varaktighet_ms', 'frekvens_hz', 'styrka_db', 'segment'])).filter(Boolean),
    } : null,
    synk: { ankare: Array.isArray(s.synk?.ankare) ? s.synk.ankare.map((x) => plocka(x, ['tagg', 'klockslag', 'video_s', 'videotyp'])) : [] },
    taggar: data.taggar.map(rensaTagg),
    logg: (Array.isArray(data.logg) ? data.logg : []).map((l) => ({
      ...plocka(l, ['nr', 'tid', 'atgard', 'tagg', 'angrar', 'kalla', 'antal', 'synk']),
      fore: l?.fore ? rensaTagg(l.fore) : null,
      efter: l?.efter ? rensaTagg(l.efter) : null,
    })),
  };
}

export function tidtext(sekunder, decimaler = 1) {
  if (!Number.isFinite(sekunder)) return '';
  const f = 10 ** decimaler;
  let enheter = Math.round(Math.max(sekunder, 0) * f);
  const rest = enheter % f;
  enheter = (enheter - rest) / f;
  const h = Math.floor(enheter / 3600);
  const m = String(Math.floor(enheter / 60) % 60).padStart(2, '0');
  const s = String(enheter % 60).padStart(2, '0');
  return `${h}:${m}:${s}${decimaler ? `.${String(rest).padStart(decimaler, '0')}` : ''}`;
}

/** Hindrar att kalkylprogram tolkar fri text som formel. */
const sakerCell = (v) => (/^[=+\-@\t\r]/.test(v) ? `'${v}` : v);
const cell = (v) => {
  const s = v === null || v === undefined ? '' : String(v);
  return /[;"\r\n]/.test(s) ? `"${s.replaceAll('"', '""')}"` : s;
};
const decimal = (v) => (Number.isFinite(v) ? v.toFixed(3).replace('.', ',') : '');

export const CSV_KOLUMNER = Object.freeze(['tagg_id', 'tidsbas', 'start_s', 'slut_s', 'tid', 'klockslag',
  'mono_ms', 'kod', 'namn', 'grupp', 'lag', 'zon', 'text', 'kalla', 'handelse_id', 'flaggad', 'status']);

/** Aktiva taggar som CSV med semikolon och BOM. */
export function tillCsv(session, schema) {
  const bas = tidsbas(session);
  const rader = [CSV_KOLUMNER.join(';')];
  for (const t of sorterade(session.taggar, bas)) {
    const sek = tid(t, bas);
    const varden = {
      tagg_id: t.id,
      tidsbas: bas,
      start_s: decimal(t.start),
      slut_s: decimal(t.slut),
      tid: bas === 'video' ? tidtext(sek) : '',
      klockslag: t.klockslag,
      mono_ms: t.mono_ms === null ? '' : Math.round(t.mono_ms),
      kod: sakerCell(t.kod),
      namn: sakerCell(String(t.emp?.handelse || schema.kod(t.kod)?.namn || t.kod)),
      grupp: t.grupp,
      lag: t.lag,
      zon: t.zon && sakerCell(String(t.zon)),
      text: sakerCell(t.text),
      kalla: t.kalla,
      handelse_id: t.emp?.handelse_id,
      flaggad: t.kontroll?.flaggad ? 'ja' : '',
      status: t.kontroll?.status,
    };
    rader.push(CSV_KOLUMNER.map((k) => cell(varden[k])).join(';'));
  }
  return `\uFEFF${rader.join('\r\n')}\r\n`;
}

export function filnamn(session, andelse, nu = new Date()) {
  const p = (n) => String(n).padStart(2, '0');
  const klocka = `${p(nu.getHours())}${p(nu.getMinutes())}${p(nu.getSeconds())}`;
  const datum = /^\d{4}-\d{2}-\d{2}$/.test(session.match.datum) ? session.match.datum : 'match';
  return `taggar_${datum}_${session.lage}_${klocka}.${andelse}`;
}
