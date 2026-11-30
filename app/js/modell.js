// Session, taggar, ändringslogg och härledning av anfall. Ren logik, ingen DOM.
// Härledningen har en motsvarighet i matchvideo/anfall.py; båda provas mot tests/fall/anfall.json.

export const SCHEMAVERSION = 1;
export const FORMAT = 'handboll-taggar';

export function nyttId() {
  if (globalThis.crypto?.randomUUID) return crypto.randomUUID();
  const b = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('');
}

const iso = (nu) => new Date(nu).toISOString();
const kopia = (x) => (x === null ? null : structuredClone(x));

export function nySession({ lage, match = {}, schema, nu = Date.now() }) {
  return {
    id: nyttId(),
    lage,
    skapad: iso(nu),
    andrad: iso(nu),
    kodschema: { id: schema.id, version: schema.version },
    match: {
      datum: match.datum || iso(nu).slice(0, 10),
      motstandare: match.motstandare || '',
      profixio: match.profixio || null,
      vi: match.vi === 'borta' ? 'borta' : 'hemma',
    },
    video: null,
    klocka: null,
    segment: [],
    synk: { ankare: [] },
    taggar: [],
    logg: [],
  };
}

export const tidsbas = (session) => (session.lage === 'live' ? 'klockslag' : 'video');

/** Taggens tid i sekunder i vald tidsbas, eller null om den saknas. */
export function tid(tagg, bas) {
  if (bas === 'video') return Number.isFinite(tagg.start) ? tagg.start : null;
  const ms = Date.parse(tagg.klockslag);
  return Number.isFinite(ms) ? ms / 1000 : null;
}

export const aktiva = (session) => session.taggar.filter((t) => !t.borttagen);

/** Aktiva taggar i tidsordning. Taggar utan tid hamnar sist. */
export function sorterade(taggar, bas) {
  return taggar
    .filter((t) => !t.borttagen)
    .map((t, i) => [t, tid(t, bas), i])
    .sort((a, b) => (a[1] ?? Infinity) - (b[1] ?? Infinity)
      || String(a[0].skapad).localeCompare(String(b[0].skapad)) || a[2] - b[2])
    .map((x) => x[0]);
}

export const hitta = (session, id) => session.taggar.find((t) => t.id === id);

/** Tom tagg med alla fält, så att exporten alltid har samma form. */
export function tomTagg(falt = {}) {
  return {
    id: falt.id || nyttId(),
    kod: '',
    grupp: '',
    lag: null,
    lag_manuell: false,
    start: null,
    slut: null,
    start_manuell: false,
    klockslag: null,
    mono_ms: null,
    segment: null,
    zon: null,
    text: '',
    kalla: 'app',
    ursprung: null,
    emp: null,
    kontroll: null,
    vissel: null,
    skapad: null,
    andrad: null,
    borttagen: false,
    ...falt,
  };
}

function logga(session, atgard, taggId, fore, efter, nu, extra = {}) {
  const nr = (session.logg.at(-1)?.nr || 0) + 1;
  session.logg.push({ nr, tid: iso(nu), atgard, tagg: taggId, fore: kopia(fore), efter: kopia(efter), ...extra });
  session.andrad = iso(nu);
  return nr;
}

export function laggTill(session, schema, falt, nu = Date.now()) {
  const kod = schema.kod(falt.kod);
  if (!kod) throw new Error(`Okänd kod: ${falt.kod}`);
  const tagg = tomTagg({
    grupp: kod.grupp,
    lag: kod.grupp === 'fas' ? kod.lag : null,
    ...falt,
    skapad: iso(nu),
  });
  session.taggar.push(tagg);
  uppdateraLag(session, schema);
  logga(session, 'skapa', tagg.id, null, tagg, nu);
  return tagg;
}

/** Ändrar fält i en tagg. Gör ingenting om inget skiljer sig. */
export function andra(session, schema, id, andringar, nu = Date.now()) {
  const tagg = hitta(session, id);
  if (!tagg) throw new Error('Taggen finns inte');
  const nytt = { ...andringar };
  if (nytt.kod !== undefined && nytt.kod !== tagg.kod && tagg.kalla !== 'emp') {
    const kod = schema.kod(nytt.kod);
    if (!kod) throw new Error(`Okänd kod: ${nytt.kod}`);
    nytt.grupp = kod.grupp;
    if (kod.grupp === 'fas') nytt.lag = kod.lag;
    if (!kod.zon && nytt.zon === undefined) nytt.zon = null;
  }
  if (nytt.start !== undefined && nytt.start !== tagg.start) nytt.start_manuell = true;
  const andrade = Object.keys(nytt).filter((k) => JSON.stringify(nytt[k]) !== JSON.stringify(tagg[k]));
  if (!andrade.length) return tagg;
  const fore = kopia(tagg);
  Object.assign(tagg, nytt, { andrad: iso(nu) });
  if (tagg.kontroll?.flaggad && (andrade.includes('start') || andrade.includes('slut'))
      && nytt.kontroll === undefined) {
    tagg.kontroll = { ...tagg.kontroll, status: 'rattad' };
  }
  uppdateraLag(session, schema);
  logga(session, 'andra', id, fore, tagg, nu);
  return tagg;
}

/** Mjuk borttagning: taggen ligger kvar i exporten så att borttagningen kan följas. */
export function taBort(session, schema, id, nu = Date.now()) {
  const tagg = hitta(session, id);
  if (!tagg || tagg.borttagen) return null;
  const fore = kopia(tagg);
  tagg.borttagen = true;
  tagg.andrad = iso(nu);
  uppdateraLag(session, schema);
  logga(session, 'ta_bort', id, fore, tagg, nu);
  return tagg;
}

const angrade = (session) => new Set(session.logg.filter((l) => l.atgard === 'angra').map((l) => l.angrar));

function aterstall(session, schema, post, nu) {
  const i = session.taggar.findIndex((t) => t.id === post.tagg);
  if (i < 0) return null;
  const fore = kopia(session.taggar[i]);
  if (post.atgard === 'skapa') session.taggar[i].borttagen = true;
  else session.taggar[i] = kopia(post.fore);
  session.taggar[i].andrad = iso(nu);
  uppdateraLag(session, schema);
  logga(session, 'angra', post.tagg, fore, session.taggar[i], nu, { angrar: post.nr });
  return session.taggar[i];
}

/** Ångrar den senaste åtgärden (skapa, ändra eller ta bort). */
export function angra(session, schema, nu = Date.now()) {
  const klara = angrade(session);
  for (let i = session.logg.length - 1; i >= 0; i -= 1) {
    const post = session.logg[i];
    if (['skapa', 'andra', 'ta_bort'].includes(post.atgard) && !klara.has(post.nr)) {
      return aterstall(session, schema, post, nu);
    }
  }
  return null;
}

/** Ångrar den senast skapade taggen, även om den ändrats efteråt (liveläget, F4). */
export function angraSenasteTagg(session, schema, nu = Date.now()) {
  const klara = angrade(session);
  for (let i = session.logg.length - 1; i >= 0; i -= 1) {
    const post = session.logg[i];
    if (post.atgard === 'skapa' && !klara.has(post.nr) && !hitta(session, post.tagg)?.borttagen) {
      return aterstall(session, schema, post, nu);
    }
  }
  return null;
}

const motsatt = (lag) => ({ vi: 'mot', mot: 'vi' }[lag] ?? null);

/**
 * Gör om fas- och utfallstaggar till anfall.
 * avslut: 'utfall', 'fasbyte' (anfall utan utfall), 'stopp' eller 'pagar'.
 */
export function harledAnfall(taggar, schema, bas) {
  const lista = [];
  let nu = null; // pågående anfall
  const lagPerTagg = new Map();
  const nytt = (lag, start, auto, startTagg) => ({
    lag, start, slut: null, utfall: null, resultat: null, zon: null, sjumeter: false,
    auto, start_tagg: startTagg, utfall_tagg: null, avslut: 'pagar',
  });
  const stang = (a, slut, avslut) => {
    // Ett automatiskt påbörjat anfall som avbryts direkt har aldrig ägt rum.
    if (a.auto && !a.sjumeter && avslut !== 'utfall' && slut - a.start < schema.kortaste_autoanfall_s) return;
    a.slut = slut;
    a.avslut = avslut;
    lista.push(a);
  };

  for (const t of sorterade(taggar, bas)) {
    const kod = schema.kod(t.kod);
    const nar = tid(t, bas);
    if (!kod || t.kalla === 'emp' || nar === null) continue;
    if (kod.grupp === 'fas') {
      const lag = t.lag_manuell ? t.lag : kod.lag;
      if (lag === null) {
        if (nu) stang(nu, nar, 'stopp');
        nu = null;
      } else if (!nu) {
        nu = nytt(lag, nar, false, t.id);
      } else if (nu.lag !== lag) {
        stang(nu, nar, 'fasbyte');
        nu = nytt(lag, nar, false, t.id);
      } else {
        nu.auto = false; // taggaren bekräftar det pågående anfallet
        nu.start_tagg = nu.start_tagg ?? t.id;
      }
    } else if (kod.grupp === 'utfall') {
      let lag = t.lag_manuell ? t.lag : (nu?.lag ?? t.lag);
      if (nu && lag !== null && nu.lag !== null && lag !== nu.lag) {
        stang(nu, nar, 'fasbyte');
        nu = null;
      }
      if (nu && nu.lag === null) nu.lag = lag;
      lag = lag ?? nu?.lag ?? null;
      lagPerTagg.set(t.id, lag);
      if (!kod.byter_fas) { // tilldömd 7-m: anfallet fortsätter, utfallet hämtas ur protokollet
        nu = nu ?? nytt(lag, null, false, null);
        nu.sjumeter = true;
        continue;
      }
      const a = nu ?? nytt(lag, null, false, null);
      Object.assign(a, { utfall: kod.id, resultat: kod.resultat, zon: t.zon, utfall_tagg: t.id });
      stang(a, nar, 'utfall');
      nu = motsatt(a.lag) ? nytt(motsatt(a.lag), nar, true, null) : null;
    }
  }
  if (nu) lista.push(nu);
  return { anfall: lista, lagPerTagg };
}

/** Det anfall som pågår vid tidpunkten t, eller null (stopp eller ingen fas än). */
export function fasVid(taggar, schema, bas, t) {
  const fore = taggar.filter((x) => { const n = tid(x, bas); return n !== null && n <= t; });
  const sista = harledAnfall(fore, schema, bas).anfall.at(-1);
  return sista?.avslut === 'pagar' ? sista : null;
}

/** Utfallstaggar utan manuellt lag får laget från anfallet de avslutar. */
export function uppdateraLag(session, schema) {
  const bas = tidsbas(session);
  const { lagPerTagg } = harledAnfall(session.taggar, schema, bas);
  for (const t of session.taggar) {
    if (!t.lag_manuell && lagPerTagg.has(t.id) && lagPerTagg.get(t.id) !== null) t.lag = lagPerTagg.get(t.id);
  }
}
