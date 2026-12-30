import { useEffect, useState } from 'react';
import { Compass, Grid3x3, Languages, Orbit, Search, Sparkles, Tag, Wifi, WifiOff } from 'lucide-react';
import type { StarRecord } from '@planetarium/shared-types';
import { searchStars } from '../lib/api';
import { formatYearLabel } from '../lib/projection';

interface ControlBarProps {
  year: number;
  fovDeg: number;
  lat: number;
  lon: number;
  loading: boolean;
  wsConnected: boolean;
  showConstellations: boolean;
  showGrid: boolean;
  showLabels: boolean;
  showSanskrit: boolean;
  showCardinals: boolean;
  showBodies: boolean;
  onYearChange: (year: number) => void;
  onLatLonChange: (lat: number, lon: number) => void;
  onToggle: (key: 'constellations' | 'grid' | 'labels' | 'sanskrit' | 'cardinals' | 'bodies') => void;
  onPickStar: (star: Partial<StarRecord> & { id: number; name: string; mag: number }) => void;
}

export function ControlBar({
  year,
  fovDeg,
  lat,
  lon,
  loading,
  wsConnected,
  showConstellations,
  showGrid,
  showLabels,
  showSanskrit,
  showCardinals,
  showBodies,
  onYearChange,
  onLatLonChange,
  onToggle,
  onPickStar,
}: ControlBarProps) {
  const [yearInput, setYearInput] = useState(String(year));
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<Array<Partial<StarRecord> & { id: number; name: string; mag: number }>>([]);
  const [openSearch, setOpenSearch] = useState(false);

  useEffect(() => {
    setYearInput(String(year));
  }, [year]);

  useEffect(() => {
    if (!query.trim()) {
      setResults([]);
      return;
    }
    const t = window.setTimeout(async () => {
      try {
        const res = await searchStars(query);
        setResults(res);
      } catch {
        setResults([]);
      }
    }, 150);
    return () => window.clearTimeout(t);
  }, [query]);

  const commitYear = () => {
    const parsed = Number.parseInt(yearInput, 10);
    if (Number.isFinite(parsed)) {
      onYearChange(Math.max(-200000, Math.min(200000, parsed)));
    } else {
      setYearInput(String(year));
    }
  };

  return (
    <header className="pointer-events-none fixed top-3 left-3 right-3 z-20 flex flex-wrap items-center justify-between gap-2">
      {/* Left: Brand + Deep-time Year */}
      <div className="pointer-events-auto flex items-center gap-3 rounded-xl border border-slate-700/60 bg-slate-950/80 px-3 py-2 backdrop-blur-md shadow-xl">
        <div className="flex items-center gap-2 pr-2 border-r border-slate-800">
          <Sparkles className="h-4 w-4 text-sky-400" />
          <span className="text-sm font-semibold tracking-tight text-slate-100">Deep-Time Sky</span>
        </div>

        <div className="flex items-center gap-2">
          <input
            type="number"
            value={yearInput}
            onChange={(e) => setYearInput(e.target.value)}
            onBlur={commitYear}
            onKeyDown={(e) => e.key === 'Enter' && commitYear()}
            title="Astronomical year (0 = 1 BCE, -5560 = 5561 BCE)"
            className="w-24 rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-xs font-mono text-sky-200 focus:border-sky-500 focus:outline-none"
          />
          <span className="min-w-[82px] text-xs font-semibold text-amber-300">
            {formatYearLabel(year)}
          </span>
          <input
            type="range"
            min={-15000}
            max={3000}
            step={10}
            value={Math.max(-15000, Math.min(3000, year))}
            onChange={(e) => onYearChange(Number(e.target.value))}
            className="hidden sm:block w-36 accent-sky-400 cursor-pointer"
          />
        </div>

        <div className="hidden lg:flex items-center gap-1.5 pl-2 border-l border-slate-800 text-[11px] text-slate-400">
          <span>Lat</span>
          <input
            type="number"
            step="0.1"
            value={lat}
            onChange={(e) => onLatLonChange(Number(e.target.value) || 0, lon)}
            className="w-14 rounded border border-slate-700 bg-slate-900 px-1.5 py-0.5 text-[11px] font-mono text-slate-200"
          />
          <span>Lon</span>
          <input
            type="number"
            step="0.1"
            value={lon}
            onChange={(e) => onLatLonChange(lat, Number(e.target.value) || 0)}
            className="w-14 rounded border border-slate-700 bg-slate-900 px-1.5 py-0.5 text-[11px] font-mono text-slate-200"
          />
        </div>
      </div>

      {/* Right: Search + Layer toggles + WS status */}
      <div className="pointer-events-auto flex items-center gap-2 rounded-xl border border-slate-700/60 bg-slate-950/80 px-2.5 py-2 backdrop-blur-md shadow-xl">
        <div className="relative">
          <div className="flex items-center gap-1.5 rounded-md border border-slate-700 bg-slate-900 px-2 py-1">
            <Search className="h-3.5 w-3.5 text-slate-400" />
            <input
              type="text"
              value={query}
              placeholder="Search (e.g. Arundhati, Vega)..."
              onFocus={() => setOpenSearch(true)}
              onBlur={() => window.setTimeout(() => setOpenSearch(false), 180)}
              onChange={(e) => setQuery(e.target.value)}
              className="w-44 bg-transparent text-xs text-slate-100 placeholder:text-slate-500 focus:outline-none"
            />
          </div>
          {openSearch && results.length > 0 && (
            <div className="absolute right-0 mt-1.5 w-72 rounded-lg border border-slate-700 bg-slate-950/95 p-1 shadow-2xl max-h-64 overflow-y-auto">
              {results.map((r) => (
                <button
                  key={r.id}
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => {
                    onPickStar(r);
                    setQuery('');
                    setOpenSearch(false);
                  }}
                  className="flex w-full items-center justify-between rounded-md px-2.5 py-1.5 text-left text-xs hover:bg-slate-800/80"
                >
                  <div>
                    <div className="font-medium text-slate-100">
                      {r.name}
                      {r.sanskrit && r.sanskrit !== r.name ? (
                        <span className="ml-1.5 text-sky-400">({r.sanskrit})</span>
                      ) : null}
                    </div>
                    <div className="text-[10px] text-slate-400">
                      {r.con ?? ''} {r.hip ? `· HIP ${r.hip}` : ''}
                    </div>
                  </div>
                  <span className="font-mono text-[10px] text-slate-400">mag {r.mag.toFixed(2)}</span>
                </button>
              ))}
            </div>
          )}
        </div>

        <ToggleBtn active={showConstellations} onClick={() => onToggle('constellations')} title="Constellations">
          <Sparkles className="h-3.5 w-3.5" />
        </ToggleBtn>
        <ToggleBtn active={showGrid} onClick={() => onToggle('grid')} title="Equatorial Grid">
          <Grid3x3 className="h-3.5 w-3.5" />
        </ToggleBtn>
        <ToggleBtn active={showLabels} onClick={() => onToggle('labels')} title="Star Labels">
          <Tag className="h-3.5 w-3.5" />
        </ToggleBtn>
        <ToggleBtn active={showSanskrit} onClick={() => onToggle('sanskrit')} title="Sanskrit / Vedic Names">
          <Languages className="h-3.5 w-3.5" />
        </ToggleBtn>
        <ToggleBtn active={showCardinals} onClick={() => onToggle('cardinals')} title="Poles / Equinoxes / Solstices">
          <Compass className="h-3.5 w-3.5" />
        </ToggleBtn>
        <ToggleBtn active={showBodies} onClick={() => onToggle('bodies')} title="Sun, Moon, Planets & Nodes">
          <Orbit className="h-3.5 w-3.5" />
        </ToggleBtn>

        <div className="hidden md:flex items-center gap-1.5 pl-2 border-l border-slate-800 text-[10px] font-mono text-slate-400">
          <span>{fovDeg.toFixed(0)}°</span>
          {loading ? <span className="text-sky-400">…</span> : null}
          <span title={wsConnected ? 'MCP Live Sync Connected' : 'MCP Live Sync Disconnected'}>
            {wsConnected ? (
              <Wifi className="h-3.5 w-3.5 text-emerald-400" />
            ) : (
              <WifiOff className="h-3.5 w-3.5 text-slate-600" />
            )}
          </span>
        </div>
      </div>
    </header>
  );
}

function ToggleBtn({
  active,
  onClick,
  title,
  children,
}: {
  active: boolean;
  onClick: () => void;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <button
      onClick={onClick}
      title={title}
      className={`rounded-md p-1.5 transition-colors ${
        active
          ? 'bg-sky-500/20 text-sky-300 border border-sky-500/40'
          : 'text-slate-400 border border-transparent hover:bg-slate-800 hover:text-slate-200'
      }`}
    >
      {children}
    </button>
  );
}
