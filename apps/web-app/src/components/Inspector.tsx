import { useState } from 'react';
import { GitCompare, X } from 'lucide-react';
import type { CompareStarsResponse, StarRecord, TimeMetadata } from '@planetarium/shared-types';
import { compareTwoStars } from '../lib/api';
import { formatDecDms, formatRaHms } from '../lib/projection';

interface InspectorProps {
  star: StarRecord;
  meta: TimeMetadata | null;
  year: number;
  month: number;
  day: number;
  hourUtc: number;
  lat: number;
  lon: number;
  onClose: () => void;
}

export function Inspector({ star, meta, year, month, day, hourUtc, lat, lon, onClose }: InspectorProps) {
  const [compareTarget, setCompareTarget] = useState(
    star.sanskrit === 'Arundhati' ? 'Vasishtha' : star.sanskrit === 'Vasishtha' ? 'Arundhati' : ''
  );
  const [comparison, setComparison] = useState<CompareStarsResponse | null>(null);
  const [compareErr, setCompareErr] = useState<string | null>(null);

  const runCompare = async () => {
    if (!compareTarget.trim()) return;
    setCompareErr(null);
    try {
      const res = await compareTwoStars({
        a: star.name || (star.hip ? `HIP ${star.hip}` : String(star.id)),
        b: compareTarget,
        year,
        month,
        day,
        hour_utc: hourUtc,
        lat,
        lon,
      });
      setComparison(res);
    } catch (e) {
      setCompareErr(e instanceof Error ? e.message : 'Comparison failed');
    }
  };

  return (
    <aside className="pointer-events-auto fixed top-20 right-3 z-20 w-80 max-w-[calc(100vw-24px)] rounded-xl border border-slate-700/70 bg-slate-950/90 p-4 backdrop-blur-md shadow-2xl">
      <div className="flex items-start justify-between gap-2 pb-3 border-b border-slate-800">
        <div>
          <h2 className="text-base font-semibold text-slate-100">
            {star.name || star.sanskrit || star.bayer || `Star ${star.id}`}
          </h2>
          <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs text-slate-400">
            {star.sanskrit && <span className="text-sky-300 font-medium">{star.sanskrit}</span>}
            {star.con && <span>· {star.con}</span>}
            {star.hip && <span>· HIP {star.hip}</span>}
            <span>· mag {star.mag.toFixed(2)}</span>
          </div>
        </div>
        <button
          onClick={onClose}
          className="rounded-md p-1 text-slate-400 hover:bg-slate-800 hover:text-slate-100"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="mt-3 space-y-2 text-xs">
        <div className="grid grid-cols-2 gap-2">
          <div className="rounded-lg bg-slate-900/70 p-2 border border-slate-800/80">
            <div className="text-[10px] uppercase tracking-wider text-slate-500">RA (of date)</div>
            <div className="mt-0.5 font-mono text-slate-100">{formatRaHms(star.ra)}</div>
          </div>
          <div className="rounded-lg bg-slate-900/70 p-2 border border-slate-800/80">
            <div className="text-[10px] uppercase tracking-wider text-slate-500">Dec (of date)</div>
            <div className="mt-0.5 font-mono text-slate-100">{formatDecDms(star.dec)}</div>
          </div>
          <div className="rounded-lg bg-slate-900/70 p-2 border border-slate-800/80">
            <div className="text-[10px] uppercase tracking-wider text-slate-500">Alt / Az</div>
            <div className="mt-0.5 font-mono text-slate-100">
              {star.alt != null && star.az != null
                ? `${star.alt.toFixed(1)}° / ${star.az.toFixed(1)}°`
                : '—'}
            </div>
          </div>
          <div className="rounded-lg bg-slate-900/70 p-2 border border-slate-800/80">
            <div className="text-[10px] uppercase tracking-wider text-slate-500">Ecliptic Lon</div>
            <div className="mt-0.5 font-mono text-slate-100">
              {star.elon != null ? `${star.elon.toFixed(2)}°` : '—'}
            </div>
          </div>
        </div>

        <div className="rounded-lg bg-slate-900/50 p-2 border border-slate-800/60 text-[11px] text-slate-400 space-y-0.5">
          <div>
            J2000: <span className="font-mono text-slate-300">{star.ra_j2000.toFixed(3)}°, {star.dec_j2000.toFixed(3)}°</span>
          </div>
          {meta && (
            <div>
              Model: <span className="font-mono text-emerald-300">{meta.precession_model}</span> · Obliq:{' '}
              <span className="font-mono text-slate-300">{meta.obliquity_deg.toFixed(3)}°</span>
            </div>
          )}
          {meta && Math.abs(meta.astronomical_year - 2000) > 2000 && (
            <div className="text-amber-300/90">
              ΔT ≈ {meta.delta_t_seconds.toFixed(0)}s (±{meta.delta_t_uncertainty_seconds.toFixed(0)}s)
            </div>
          )}
        </div>

        {/* Pair comparison helper */}
        <div className="pt-2 border-t border-slate-800">
          <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-medium text-slate-300">
            <GitCompare className="h-3.5 w-3.5 text-sky-400" />
            Compare with another star
          </div>
          <div className="flex gap-1.5">
            <input
              type="text"
              value={compareTarget}
              onChange={(e) => setCompareTarget(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && runCompare()}
              placeholder="e.g. Vasishtha, Mizar, Polaris"
              className="flex-1 rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-slate-100 focus:border-sky-500 focus:outline-none"
            />
            <button
              onClick={runCompare}
              className="rounded-md bg-sky-500/20 border border-sky-500/40 px-2.5 py-1 text-xs font-medium text-sky-200 hover:bg-sky-500/30"
            >
              Go
            </button>
          </div>
          {compareErr && <div className="mt-1 text-[11px] text-rose-400">{compareErr}</div>}
          {comparison && (
            <div className="mt-2 rounded-lg bg-slate-900/80 p-2 border border-sky-500/30 text-[11px] space-y-1">
              <div className="text-slate-200 font-medium">
                Separation: <span className="font-mono text-sky-300">{comparison.angular_separation_arcmin.toFixed(2)}′</span>{' '}
                ({comparison.angular_separation_deg.toFixed(3)}°)
              </div>
              <div className="text-slate-300">
                RA Leader: <span className="font-semibold text-amber-300">{comparison.ra_leader}</span> (ΔRA{' '}
                <span className="font-mono">{comparison.delta_ra_deg.toFixed(4)}°</span>)
              </div>
              <div className="text-slate-300">
                Ecliptic Leader: <span className="font-semibold text-emerald-300">{comparison.ecliptic_leader}</span>
              </div>
              {comparison.rising_order?.note && (
                <div className="text-slate-400">{comparison.rising_order.note}</div>
              )}
            </div>
          )}
        </div>
      </div>
    </aside>
  );
}
