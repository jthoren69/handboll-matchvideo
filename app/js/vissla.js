// Visseldetektering (kravspec kapitel 6). Ren logik: tar ett effektspektrum i dB per ruta,
// som AnalyserNode.getFloatFrequencyData ger, och rapporterar visselkandidater.
// Samma kod används av mätningen mot ljudspår (tools/vissla_matning.mjs). Inget ljud sparas.

export const STANDARD = Object.freeze({
  fran_hz: 3300, // bandet där domarvisslans grundton ligger
  till_hz: 4300,
  bred_fran_hz: 300, // bredband att jämföra med
  bred_till_hz: 8000,
  andel_db: -5, // tonens andel av bredbandet; justerbar tröskel (högre = färre larm)
  ton_db: 6, // tonen mot medel i bandet: smal topp, inte brus
  minsta_ms: 150, // stabil ton minst så länge
  hopp_hz: 150, // största frekvensändring mellan rutor
  svaj_hz: 250, // största frekvensomfång inom en ton: visslan är stabil, röster glider
  glapp_ms: 50, // kortare avbrott bryter inte tonen
  ihop_ms: 600, // signaler så tätt räknas som en vissling
});

// Kalibrerat mot testmatchens ljud 2026-11-30 (docs/vissla.md). Känsligheten väljs i appen.
export const KANSLIGHET = Object.freeze({ lag: -3, normal: -5, hog: -7 });

const iEffekt = (db) => 10 ** (db / 10);

/** Särdrag för en ruta: toppens frekvens, andel av bredbandet och tonalitet (dB). */
export function sardrag(spektrum, samplingsfrekvens, fftStorlek, s = STANDARD) {
  const binHz = samplingsfrekvens / fftStorlek;
  const bin = (hz) => Math.min(Math.round(hz / binHz), spektrum.length - 1);
  let bred = 0;
  for (let k = bin(s.bred_fran_hz); k <= bin(s.bred_till_hz); k += 1) bred += iEffekt(spektrum[k]);
  let topp = bin(s.fran_hz);
  let summa = 0;
  let antal = 0;
  for (let k = bin(s.fran_hz); k <= bin(s.till_hz); k += 1) {
    if (spektrum[k] > spektrum[topp]) topp = k;
    summa += iEffekt(spektrum[k]);
    antal += 1;
  }
  let toppEffekt = 0;
  for (let k = topp - 2; k <= topp + 2; k += 1) toppEffekt += iEffekt(spektrum[k]);
  // Toppens frekvens förfinas med en parabel genom de tre högsta binnen.
  const [a, b, c] = [spektrum[topp - 1], spektrum[topp], spektrum[topp + 1]];
  const forskjutning = a - 2 * b + c < 0 ? (0.5 * (a - c)) / (a - 2 * b + c) : 0;
  return {
    hz: (topp + forskjutning) * binHz,
    andel_db: 10 * Math.log10(toppEffekt / (bred || 1e-30)),
    ton_db: 10 * Math.log10(toppEffekt / 5 / ((summa / antal) || 1e-30)),
  };
}

/**
 * Följer tonen ruta för ruta, utifrån särdragen. ny(sardrag, tid_s) ger avslutade visslor.
 */
export function skapaFoljare(installningar = {}) {
  const s = { ...STANDARD, ...installningar };
  let ton = null; // pågående ton: { start, senast, hz[], styrka }
  let vissling = null; // tonerna slås ihop till en vissling
  const klara = [];

  const avslutaTon = () => {
    const stabil = ton && Math.max(...ton.hz) - Math.min(...ton.hz) <= s.svaj_hz;
    if (ton && stabil && (ton.senast - ton.start) * 1000 >= s.minsta_ms) {
      const hz = [...ton.hz].sort((x, y) => x - y)[Math.floor(ton.hz.length / 2)];
      if (vissling && (ton.start - vissling.slut_s) * 1000 <= s.ihop_ms) {
        vissling.slut_s = ton.senast;
        vissling.styrka_db = Math.max(vissling.styrka_db, ton.styrka);
        vissling.toner += 1;
      } else {
        if (vissling) klara.push(vissling);
        vissling = { start_s: ton.start, slut_s: ton.senast, frekvens_hz: hz, styrka_db: ton.styrka, toner: 1 };
      }
    }
    ton = null;
  };
  const leverera = (tid) => {
    if (vissling && !ton && (tid - vissling.slut_s) * 1000 > s.ihop_ms) { klara.push(vissling); vissling = null; }
    return klara.splice(0).map((v) => ({
      ...v, start_s: avrunda(v.start_s), slut_s: avrunda(v.slut_s),
      varaktighet_ms: Math.round((v.slut_s - v.start_s) * 1000),
      frekvens_hz: Math.round(v.frekvens_hz), styrka_db: Math.round(v.styrka_db * 10) / 10,
    }));
  };

  return {
    installningar: s,
    ny(f, tid) {
      const traff = f.andel_db >= s.andel_db && f.ton_db >= s.ton_db;
      if (traff && ton && Math.abs(f.hz - ton.hz.at(-1)) <= s.hopp_hz) {
        ton.senast = tid;
        ton.hz.push(f.hz);
        ton.styrka = Math.max(ton.styrka, f.andel_db);
      } else if (traff) {
        avslutaTon();
        ton = { start: tid, senast: tid, hz: [f.hz], styrka: f.andel_db };
      } else if (ton && (tid - ton.senast) * 1000 > s.glapp_ms) {
        avslutaTon();
      }
      return leverera(tid);
    },
    slut(tid) {
      avslutaTon();
      if (vissling) { klara.push(vissling); vissling = null; }
      return leverera(tid);
    },
  };
}

/**
 * Detektor för spektrum direkt. ny(spektrum, tid_s) ger en vissling när den är avslutad:
 * { start_s, slut_s, varaktighet_ms, frekvens_hz, styrka_db }. slut(tid_s) tömmer det som pågår.
 */
export function skapaDetektor(samplingsfrekvens, fftStorlek, installningar = {}) {
  const foljare = skapaFoljare(installningar);
  const s = foljare.installningar;
  return {
    installningar: s,
    ny: (spektrum, tid) => foljare.ny(sardrag(spektrum, samplingsfrekvens, fftStorlek, s), tid),
    slut: (tid) => foljare.slut(tid),
  };
}

const avrunda = (t) => Math.round(t * 1000) / 1000;
