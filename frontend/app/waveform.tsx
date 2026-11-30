// Each path is a fine trace of the same signal, with a slightly different phase.
const traces = Array.from({length: 19}, (_, trace) => {
  const phase = (trace - 9) / 9;
  const points = Array.from({length: 301}, (_, i) => {
    const x = i / 300;
    const swell = (center: number, spread: number) => Math.exp(-(((x - center) / spread) ** 2));
    const envelope = 9 + 39 * swell(.24, .12) + 76 * swell(.55, .16) + 45 * swell(.83, .14);
    const y = 106 + Math.sin(31*x + phase*2 + 4*x*x) * envelope * (.88 + .12*Math.cos(phase*3)) + 10*phase;
    return (i ? "L" : "M") + (x*600).toFixed(1) + " " + y.toFixed(1);
  });
  return points.join(" ");
});

export default function Waveform() {
  return <svg className="waveform" viewBox="0 0 600 212" fill="none" aria-hidden="true" preserveAspectRatio="none">
    {traces.map((path,i)=><path key={i} d={path} stroke="currentColor" strokeWidth={i===9?1.8:1} opacity={.32+.52*(1-Math.abs(i-9)/9)}/>)}
  </svg>;
}
