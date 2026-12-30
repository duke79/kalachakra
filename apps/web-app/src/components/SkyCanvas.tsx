import { useEffect, useRef } from 'react';
import type { CardinalPoint, ConstellationLine, SolarBodyRecord, StarRecord } from '@planetarium/shared-types';
import { bvToColor, fovToScale, projectStereo } from '../lib/projection';

interface SkyCanvasProps {
  stars: StarRecord[];
  bodies: SolarBodyRecord[];
  constellations: ConstellationLine[];
  cardinals: CardinalPoint[];
  centerRa: number;
  centerDec: number;
  fovDeg: number;
  showConstellations: boolean;
  showGrid: boolean;
  showLabels: boolean;
  showSanskrit: boolean;
  showCardinals: boolean;
  showBodies: boolean;
  highlightedIds: Set<number>;
  selectedStarId: number | null;
  onCenterChange: (ra: number, dec: number) => void;
  onFovChange: (fov: number) => void;
  onSelectStar: (star: StarRecord | null) => void;
}

export function SkyCanvas({
  stars,
  bodies,
  constellations,
  cardinals,
  centerRa,
  centerDec,
  fovDeg,
  showConstellations,
  showGrid,
  showLabels,
  showSanskrit,
  showCardinals,
  showBodies,
  highlightedIds,
  selectedStarId,
  onCenterChange,
  onFovChange,
  onSelectStar,
}: SkyCanvasProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const dragRef = useRef<{
    active: boolean;
    moved: boolean;
    startX: number;
    startY: number;
    startRa: number;
    startDec: number;
  }>({ active: false, moved: false, startX: 0, startY: 0, startRa: centerRa, startDec: centerDec });
  const projectedRef = useRef<Array<{ star: StarRecord; x: number; y: number }>>([]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const draw = () => {
      const dpr = window.devicePixelRatio || 1;
      const rect = canvas.getBoundingClientRect();
      const width = Math.max(1, rect.width);
      const height = Math.max(1, rect.height);
      if (canvas.width !== Math.round(width * dpr) || canvas.height !== Math.round(height * dpr)) {
        canvas.width = Math.round(width * dpr);
        canvas.height = Math.round(height * dpr);
      }

      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      // Subtle deep-night radial backdrop
      const grad = ctx.createRadialGradient(
        width / 2,
        height / 2,
        20,
        width / 2,
        height / 2,
        Math.max(width, height) * 0.7
      );
      grad.addColorStop(0, '#0a1224');
      grad.addColorStop(1, '#04070f');
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, width, height);

      const scale = fovToScale(fovDeg, width, height);
      const cx = width / 2;
      const cy = height / 2;

      // 1. Equatorial coordinate grid
      if (showGrid) {
        ctx.strokeStyle = 'rgba(56, 86, 130, 0.28)';
        ctx.lineWidth = 0.8;
        for (let dec = -75; dec <= 75; dec += 15) {
          ctx.beginPath();
          let started = false;
          for (let ra = 0; ra <= 360; ra += 4) {
            const p = projectStereo(ra, dec, centerRa, centerDec, scale, cx, cy);
            if (!p.visible) {
              started = false;
              continue;
            }
            if (!started) {
              ctx.moveTo(p.x, p.y);
              started = true;
            } else {
              ctx.lineTo(p.x, p.y);
            }
          }
          ctx.stroke();
        }
        for (let ra = 0; ra < 360; ra += 30) {
          ctx.beginPath();
          let started = false;
          for (let dec = -84; dec <= 84; dec += 3) {
            const p = projectStereo(ra, dec, centerRa, centerDec, scale, cx, cy);
            if (!p.visible) {
              started = false;
              continue;
            }
            if (!started) {
              ctx.moveTo(p.x, p.y);
              started = true;
            } else {
              ctx.lineTo(p.x, p.y);
            }
          }
          ctx.stroke();
        }
      }

      // Build star map for constellations
      const starsById = new Map<number, StarRecord>();
      for (const s of stars) starsById.set(s.id, s);

      // 2. Constellation stick lines
      if (showConstellations) {
        ctx.strokeStyle = 'rgba(96, 165, 250, 0.25)';
        ctx.lineWidth = 1.05;
        ctx.beginPath();
        for (const con of constellations) {
          for (const [idA, idB] of con.segments) {
            const a = starsById.get(idA);
            const b = starsById.get(idB);
            if (!a || !b) continue;
            const pa = projectStereo(a.ra, a.dec, centerRa, centerDec, scale, cx, cy);
            const pb = projectStereo(b.ra, b.dec, centerRa, centerDec, scale, cx, cy);
            if (!pa.visible || !pb.visible) continue;
            if (Math.hypot(pa.x - pb.x, pa.y - pb.y) > Math.max(width, height)) continue;
            ctx.moveTo(pa.x, pa.y);
            ctx.lineTo(pb.x, pb.y);
          }
        }
        ctx.stroke();
      }

      // 3. Stars + projected cache for click hit-testing
      const hitCache: Array<{ star: StarRecord; x: number; y: number }> = [];
      ctx.font = '11px ui-sans-serif, system-ui, -apple-system, sans-serif';
      ctx.textBaseline = 'middle';

      for (const s of stars) {
        const p = projectStereo(s.ra, s.dec, centerRa, centerDec, scale, cx, cy);
        if (!p.visible || p.x < -30 || p.x > width + 30 || p.y < -30 || p.y > height + 30) {
          continue;
        }
        const isHighlighted = highlightedIds.has(s.id);
        const isSelected = selectedStarId === s.id;
        hitCache.push({ star: s, x: p.x, y: p.y });

        // Visual radius tuned for realistic night-sky dynamic range
        const magBoost = fovDeg < 25 ? 0.8 : 0;
        const radius = Math.max(0.55, (6.8 - s.mag + magBoost) * 0.56);
        const color = bvToColor(s.bv);

        if (s.mag < 2.2 || isHighlighted || isSelected) {
          const glow = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, radius * 4.2);
          glow.addColorStop(0, `${color}aa`);
          glow.addColorStop(1, 'rgba(0,0,0,0)');
          ctx.fillStyle = glow;
          ctx.beginPath();
          ctx.arc(p.x, p.y, radius * 4.2, 0, Math.PI * 2);
          ctx.fill();
        }

        ctx.fillStyle = color;
        ctx.beginPath();
        ctx.arc(p.x, p.y, radius, 0, Math.PI * 2);
        ctx.fill();

        if (isHighlighted || isSelected) {
          ctx.strokeStyle = isSelected ? '#facc15' : '#38bdf8';
          ctx.lineWidth = isSelected ? 2 : 1.5;
          ctx.beginPath();
          ctx.arc(p.x, p.y, Math.max(9, radius + 6), 0, Math.PI * 2);
          ctx.stroke();
        }

        const shouldLabel =
          isHighlighted ||
          isSelected ||
          (showLabels &&
            (s.mag <= 2.35 ||
              (showSanskrit && Boolean(s.sanskrit) && fovDeg <= 100) ||
              (fovDeg <= 30 && Boolean(s.name || s.sanskrit))));

        if (shouldLabel) {
          const primary = s.name || s.sanskrit || s.bayer || '';
          const text =
            showSanskrit && s.sanskrit && s.sanskrit !== primary
              ? `${primary} · ${s.sanskrit}`
              : primary;
          if (text) {
            ctx.fillStyle = isSelected ? '#fef08a' : isHighlighted ? '#7dd3fc' : 'rgba(226, 232, 240, 0.85)';
            ctx.fillText(text, p.x + radius + 6, p.y);
          }
        }
      }
      projectedRef.current = hitCache;

      // 4. Cardinal points (NCP, SCP, Equinoxes, Solstices)
      if (showCardinals) {
        ctx.font = '600 11px ui-sans-serif, system-ui, sans-serif';
        for (const c of cardinals) {
          const p = projectStereo(c.ra, c.dec, centerRa, centerDec, scale, cx, cy);
          if (!p.visible || p.x < -20 || p.x > width + 20 || p.y < -20 || p.y > height + 20) {
            continue;
          }
          const isPole = c.key === 'ncp' || c.key === 'scp';
          ctx.strokeStyle = isPole ? '#f59e0b' : '#34d399';
          ctx.lineWidth = 1.4;
          ctx.beginPath();
          ctx.moveTo(p.x - 7, p.y);
          ctx.lineTo(p.x + 7, p.y);
          ctx.moveTo(p.x, p.y - 7);
          ctx.lineTo(p.x, p.y + 7);
          ctx.stroke();

          ctx.fillStyle = isPole ? '#fbbf24' : '#6ee7b7';
          const shortLabel = isPole ? (c.key === 'ncp' ? 'NCP (North Pole)' : 'SCP (South Pole)') : c.label;
          ctx.fillText(shortLabel, p.x + 10, p.y - 6);
        }
      }

      // 5. Solar system bodies (Sun, Moon, planets, Rahu/Ketu)
      if (showBodies && bodies.length > 0) {
        ctx.font = '600 11px ui-sans-serif, system-ui, sans-serif';
        for (const b of bodies) {
          const p = projectStereo(b.ra, b.dec, centerRa, centerDec, scale, cx, cy);
          if (!p.visible || p.x < -30 || p.x > width + 30 || p.y < -30 || p.y > height + 30) {
            continue;
          }
          const isNode = b.key === 'rahu' || b.key === 'ketu';
          const r = b.key === 'sun' ? 9 : b.key === 'moon' ? 7 : isNode ? 4.5 : 4.2;

          if (isNode) {
            ctx.strokeStyle = b.color;
            ctx.lineWidth = 1.4;
            ctx.beginPath();
            ctx.arc(p.x, p.y, r, 0, Math.PI * 2);
            ctx.stroke();
          } else {
            const glow = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, r * 3.4);
            glow.addColorStop(0, `${b.color}cc`);
            glow.addColorStop(1, 'rgba(0,0,0,0)');
            ctx.fillStyle = glow;
            ctx.beginPath();
            ctx.arc(p.x, p.y, r * 3.4, 0, Math.PI * 2);
            ctx.fill();

            ctx.fillStyle = b.color;
            ctx.beginPath();
            ctx.arc(p.x, p.y, r, 0, Math.PI * 2);
            ctx.fill();
          }

          ctx.fillStyle = b.color;
          const label = showSanskrit && b.sanskrit && b.sanskrit !== b.name ? `${b.name} (${b.sanskrit})` : b.name;
          ctx.fillText(label, p.x + r + 6, p.y);
        }
      }

      // Subtle crosshair at view center
      ctx.strokeStyle = 'rgba(148, 163, 184, 0.25)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(cx - 8, cy);
      ctx.lineTo(cx + 8, cy);
      ctx.moveTo(cx, cy - 8);
      ctx.lineTo(cx, cy + 8);
      ctx.stroke();
    };

    draw();
    window.addEventListener('resize', draw);
    return () => window.removeEventListener('resize', draw);
  }, [
    stars,
    bodies,
    constellations,
    cardinals,
    centerRa,
    centerDec,
    fovDeg,
    showConstellations,
    showGrid,
    showLabels,
    showSanskrit,
    showCardinals,
    showBodies,
    highlightedIds,
    selectedStarId,
  ]);

  const handlePointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    dragRef.current = {
      active: true,
      moved: false,
      startX: e.clientX,
      startY: e.clientY,
      startRa: centerRa,
      startDec: centerDec,
    };
    e.currentTarget.setPointerCapture(e.pointerId);
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (!dragRef.current.active) return;
    const dx = e.clientX - dragRef.current.startX;
    const dy = e.clientY - dragRef.current.startY;
    if (Math.hypot(dx, dy) > 3) dragRef.current.moved = true;

    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const degPerPx = fovDeg / Math.min(rect.width, rect.height);
    // East is left, so dragging right increases RA
    const cosLat = Math.max(0.18, Math.cos((dragRef.current.startDec * Math.PI) / 180));
    const nextRa = ((dragRef.current.startRa + (dx * degPerPx) / cosLat) % 360 + 360) % 360;
    const nextDec = Math.max(-89.5, Math.min(89.5, dragRef.current.startDec + dy * degPerPx));
    onCenterChange(nextRa, nextDec);
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const wasMoved = dragRef.current.moved;
    dragRef.current.active = false;
    e.currentTarget.releasePointerCapture(e.pointerId);

    if (!wasMoved) {
      const rect = e.currentTarget.getBoundingClientRect();
      const mx = e.clientX - rect.left;
      const my = e.clientY - rect.top;
      let best: StarRecord | null = null;
      let bestDist = 16;
      for (const item of projectedRef.current) {
        const d = Math.hypot(item.x - mx, item.y - my);
        if (d < bestDist) {
          bestDist = d;
          best = item.star;
        }
      }
      onSelectStar(best);
    }
  };

  const handleWheel = (e: React.WheelEvent<HTMLCanvasElement>) => {
    e.preventDefault();
    const factor = e.deltaY > 0 ? 1.16 : 0.86;
    onFovChange(Math.max(0.5, Math.min(165, fovDeg * factor)));
  };

  return (
    <canvas
      ref={canvasRef}
      onPointerDown={handlePointerDown}
      onPointerMove={handlePointerMove}
      onPointerUp={handlePointerUp}
      onWheel={handleWheel}
      className="w-full h-full block cursor-grab active:cursor-grabbing"
    />
  );
}
