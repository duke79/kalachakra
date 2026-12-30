const DEG2RAD = Math.PI / 180;

export interface ProjectedPoint {
  x: number;
  y: number;
  visible: boolean;
  cosC: number;
}

/**
 * Stereographic projection centered at (centerRa, centerDec) in degrees.
 * East increases to the left (standard sky-chart orientation looking up from Earth).
 */
export function projectStereo(
  raDeg: number,
  decDeg: number,
  centerRaDeg: number,
  centerDecDeg: number,
  scale: number,
  cx: number,
  cy: number
): ProjectedPoint {
  const r = raDeg * DEG2RAD;
  const d = decDeg * DEG2RAD;
  const r0 = centerRaDeg * DEG2RAD;
  const d0 = centerDecDeg * DEG2RAD;

  const dr = r - r0;
  const sinD = Math.sin(d);
  const cosD = Math.cos(d);
  const sinD0 = Math.sin(d0);
  const cosD0 = Math.cos(d0);
  const cosC = sinD0 * sinD + cosD0 * cosD * Math.cos(dr);

  if (cosC <= -0.92) {
    return { x: -9999, y: -9999, visible: false, cosC };
  }

  const k = 2 / (1 + cosC);
  const x = cx - k * cosD * Math.sin(dr) * scale;
  const y = cy - k * (cosD0 * sinD - sinD0 * cosD * Math.cos(dr)) * scale;
  return { x, y, visible: true, cosC };
}

export function fovToScale(fovDeg: number, width: number, height: number): number {
  const clamped = Math.max(0.5, Math.min(175, fovDeg));
  const halfRad = (clamped / 2) * DEG2RAD;
  const projRadius = 2 * Math.tan(halfRad / 2);
  return (Math.min(width, height) * 0.48) / projRadius;
}

export function bvToColor(bv: number): string {
  if (bv < -0.1) return '#9bbcff';
  if (bv < 0.25) return '#cad8ff';
  if (bv < 0.55) return '#f5f7ff';
  if (bv < 0.85) return '#fff1d6';
  if (bv < 1.25) return '#ffd2a1';
  if (bv < 1.65) return '#ffad6e';
  return '#ff8a5b';
}

export function formatYearLabel(astroYear: number): string {
  if (astroYear <= 0) {
    return `${1 - astroYear} BCE`;
  }
  return `${astroYear} CE`;
}

export function formatRaHms(raDeg: number): string {
  const totalHours = ((raDeg % 360) + 360) % 360 / 15;
  const h = Math.floor(totalHours);
  const mFloat = (totalHours - h) * 60;
  const m = Math.floor(mFloat);
  const s = (mFloat - m) * 60;
  return `${h.toString().padStart(2, '0')}h ${m.toString().padStart(2, '0')}m ${s.toFixed(1).padStart(4, '0')}s`;
}

export function formatDecDms(decDeg: number): string {
  const sign = decDeg < 0 ? '-' : '+';
  const abs = Math.abs(decDeg);
  const d = Math.floor(abs);
  const mFloat = (abs - d) * 60;
  const m = Math.floor(mFloat);
  const s = (mFloat - m) * 60;
  return `${sign}${d.toString().padStart(2, '0')}° ${m.toString().padStart(2, '0')}′ ${s.toFixed(1).padStart(4, '0')}″`;
}
