// Mikrofonen till visseldetektorn. Ljudet analyseras i minnet och sparas aldrig.

import { skapaDetektor } from './vissla.js';

const FFT = 2048;
const INTERVALL_MS = 20;

/**
 * Startar avlyssningen. vidVissling får varje vissling med klockslag (ISO) och mono_ms
 * (performance.now) för visslans start. Måste anropas från ett tryck (iPhone kräver det).
 */
export async function startaMikrofon({ installningar = {}, vidVissling, vidStopp = () => {} }) {
  if (!navigator.mediaDevices?.getUserMedia) throw new Error('Webbläsaren ger inte tillgång till mikrofonen');
  const strom = await navigator.mediaDevices.getUserMedia({
    // Brusreducering och automatisk nivå kan ta bort just visslan.
    audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: 1 },
  });
  const Kontext = window.AudioContext || window.webkitAudioContext;
  const ctx = new Kontext();
  await ctx.resume();
  const analys = ctx.createAnalyser();
  analys.fftSize = FFT;
  analys.smoothingTimeConstant = 0;
  ctx.createMediaStreamSource(strom).connect(analys);
  const spektrum = new Float32Array(analys.frequencyBinCount);
  const detektor = skapaDetektor(ctx.sampleRate, FFT, installningar);
  let forra = -1;

  const timer = setInterval(() => {
    const t = ctx.currentTime;
    if (t === forra) return; // pausat ljud (appen i bakgrunden)
    forra = t;
    const perf = performance.now();
    const nu = Date.now();
    analys.getFloatFrequencyData(spektrum);
    for (const v of detektor.ny(spektrum, t)) {
      const sedan = (t - v.start_s) * 1000;
      vidVissling({ ...v, klockslag: new Date(nu - sedan).toISOString(), mono_ms: Math.round((perf - sedan) * 10) / 10 });
    }
  }, INTERVALL_MS);

  const spar = strom.getAudioTracks()[0];
  spar?.addEventListener('ended', () => vidStopp());
  const vakna = () => { if (document.visibilityState === 'visible' && ctx.state !== 'running') ctx.resume().catch(() => {}); };
  document.addEventListener('visibilitychange', vakna);

  return {
    samplingsfrekvens: ctx.sampleRate,
    vakna,
    stoppa() {
      clearInterval(timer);
      document.removeEventListener('visibilitychange', vakna);
      strom.getTracks().forEach((s) => s.stop());
      ctx.close().catch(() => {});
    },
  };
}
