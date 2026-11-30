// Kodschemat (kravspec kapitel 4). Ren logik, ingen DOM.

// Tangenter som styr uppspelning och redigering. Kodschemat får inte använda dem.
export const UPPTAGNA_TANGENTER = Object.freeze([
  ' ', 'arrowleft', 'arrowright', 'arrowup', 'arrowdown', ',', '.', '+', '-', '0',
  'n', 'p', 'enter', 'i', 'o', 't', 'u', 'delete', 'escape', 'backspace', '?',
]);

const GRUPPER = ['fas', 'utfall', 'ovrigt'];
export const RESULTAT = Object.freeze(['mal', 'raddning', 'utanfor', 'tekniskt_fel', 'sjumeter']);

/** Kontrollerar schemat och lägger till uppslag. Kastar Error med en läsbar förklaring. */
export function tolkaSchema(data) {
  if (!data || typeof data !== 'object') throw new Error('Kodschemat saknas');
  for (const falt of ['id', 'version', 'koder', 'zoner']) {
    if (data[falt] === undefined) throw new Error(`Kodschemat saknar ${falt}`);
  }
  const koder = new Map();
  const tangenter = new Map();
  const upptagen = (vad, tangent) => {
    if (!tangent) return;
    const t = String(tangent).toLowerCase();
    if (UPPTAGNA_TANGENTER.includes(t)) throw new Error(`${vad}: tangenten ${t} är upptagen av uppspelningen`);
    if (tangenter.has(t)) throw new Error(`${vad}: tangenten ${t} används redan av ${tangenter.get(t)}`);
    tangenter.set(t, vad);
  };
  for (const kod of data.koder) {
    if (!kod.id || !kod.namn) throw new Error('Varje kod behöver id och namn');
    if (koder.has(kod.id)) throw new Error(`Koden ${kod.id} finns två gånger`);
    if (!GRUPPER.includes(kod.grupp)) throw new Error(`${kod.id}: okänd grupp ${kod.grupp}`);
    if (kod.grupp === 'utfall' && !RESULTAT.includes(kod.resultat)) {
      throw new Error(`${kod.id}: resultat måste vara ett av ${RESULTAT.join(', ')}`);
    }
    if (kod.grupp === 'fas' && ![null, 'vi', 'mot'].includes(kod.lag)) {
      throw new Error(`${kod.id}: lag måste vara vi, mot eller null`);
    }
    upptagen(kod.id, kod.tangent);
    koder.set(kod.id, kod);
  }
  const zoner = new Map();
  for (const zon of [...data.zoner, ...(data.zoner_ur_protokoll || [])]) {
    if (!zon.id || !zon.namn) throw new Error('Varje zon behöver id och namn');
    if (zoner.has(zon.id)) throw new Error(`Zonen ${zon.id} finns två gånger`);
    zoner.set(zon.id, zon);
  }
  for (const zon of data.zoner) upptagen(`zon ${zon.id}`, zon.tangent);
  return {
    ...data,
    fonster: { fore_s: 6, efter_s: 2, ...data.fonster },
    zonvisning_s: data.zonvisning_s ?? 2,
    andra_senaste: data.andra_senaste ?? 5,
    kortaste_autoanfall_s: data.kortaste_autoanfall_s ?? 5,
    visselfonster_s: data.visselfonster_s ?? 8,
    kod: (id) => koder.get(id),
    zon: (id) => zoner.get(id),
    iGrupp: (grupp) => data.koder.filter((k) => k.grupp === grupp),
    medTangent: (tangent) => {
      const t = tangent.toLowerCase();
      const kod = data.koder.find((k) => k.tangent?.toLowerCase() === t);
      if (kod) return { kod };
      const zon = data.zoner.find((z) => z.tangent?.toLowerCase() === t);
      return zon ? { zon } : null;
    },
  };
}
