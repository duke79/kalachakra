import { useCallback, useEffect, useMemo, useState } from 'react';
import type { ClaimPreset, ConstellationLine, SkyResponse, StarRecord } from '@planetarium/shared-types';
import { ControlBar } from './components/ControlBar';
import { Inspector } from './components/Inspector';
import { PresetsBar } from './components/PresetsBar';
import { SkyCanvas } from './components/SkyCanvas';
import { fetchCatalogMeta, fetchSky } from './lib/api';
import { connectSkySocket } from './lib/ws';

export default function App() {
  const [year, setYear] = useState(2026);
  const [month, setMonth] = useState(12);
  const [day, setDay] = useState(30);
  const [hourUtc, setHourUtc] = useState(18.0);
  const [lat, setLat] = useState(29.97); // Kurukshetra default
  const [lon, setLon] = useState(76.88);

  const [centerRa, setCenterRa] = useState(38.0);
  const [centerDec, setCenterDec] = useState(85.0);
  const [fovDeg, setFovDeg] = useState(75.0);

  const [showConstellations, setShowConstellations] = useState(true);
  const [showGrid, setShowGrid] = useState(true);
  const [showLabels, setShowLabels] = useState(true);
  const [showSanskrit, setShowSanskrit] = useState(true);
  const [showCardinals, setShowCardinals] = useState(true);
  const [showBodies, setShowBodies] = useState(true);

  const [sky, setSky] = useState<SkyResponse | null>(null);
  const [constellations, setConstellations] = useState<ConstellationLine[]>([]);
  const [presets, setPresets] = useState<ClaimPreset[]>([]);
  const [highlightedNames, setHighlightedNames] = useState<string[]>(['Polaris', 'Mizar', 'Alcor']);
  const [selectedStarId, setSelectedStarId] = useState<number | null>(null);
  const [loading, setLoading] = useState(false);
  const [wsConnected, setWsConnected] = useState(false);
  const [toast, setToast] = useState<string | null>(null);

  // Load static catalog meta (constellations + claim presets)
  useEffect(() => {
    fetchCatalogMeta()
      .then((meta) => {
        setConstellations(meta.constellations);
        setPresets(meta.presets);
      })
      .catch((err) => console.error('Failed to load catalog meta:', err));
  }, []);

  // Re-fetch sky when epoch or observer changes
  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    fetchSky({ year, month, day, hour_utc: hourUtc, lat, lon, mag_limit: 6.5 })
      .then((data) => {
        if (!cancelled) setSky(data);
      })
      .catch((err) => console.error('Failed to fetch sky:', err))
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [year, month, day, hourUtc, lat, lon]);

  // Live MCP WebSocket bridge
  useEffect(() => {
    return connectSkySocket(
      (cmd) => {
        if (cmd.year !== undefined) setYear(cmd.year);
        if (cmd.month !== undefined) setMonth(cmd.month);
        if (cmd.day !== undefined) setDay(cmd.day);
        if (cmd.hour_utc !== undefined) setHourUtc(cmd.hour_utc);
        if (cmd.lat !== undefined) setLat(cmd.lat);
        if (cmd.lon !== undefined) setLon(cmd.lon);
        if (cmd.center_ra !== undefined && cmd.center_dec !== undefined) {
          setCenterRa(cmd.center_ra);
          setCenterDec(cmd.center_dec);
        }
        if (cmd.fov_deg !== undefined) setFovDeg(cmd.fov_deg);
        if (cmd.highlights) setHighlightedNames(cmd.highlights);
        if (cmd.note) {
          setToast(cmd.note);
          window.setTimeout(() => setToast(null), 5000);
        }
      },
      (connected) => setWsConnected(connected)
    );
  }, []);

  const stars = sky?.stars ?? [];
  const highlightedIds = useMemo(() => {
    const out = new Set<number>();
    const lowerSet = new Set(highlightedNames.map((n) => n.trim().toLowerCase()));
    if (lowerSet.size === 0) return out;
    for (const s of stars) {
      if (
        (s.name && lowerSet.has(s.name.toLowerCase())) ||
        (s.sanskrit && lowerSet.has(s.sanskrit.toLowerCase())) ||
        (s.hip != null && (lowerSet.has(`hip ${s.hip}`) || lowerSet.has(String(s.hip))))
      ) {
        out.add(s.id);
      }
    }
    return out;
  }, [stars, highlightedNames]);

  const selectedStar = useMemo(
    () => stars.find((s) => s.id === selectedStarId) ?? null,
    [stars, selectedStarId]
  );

  const handleToggle = useCallback(
    (key: 'constellations' | 'grid' | 'labels' | 'sanskrit' | 'cardinals' | 'bodies') => {
      if (key === 'constellations') setShowConstellations((v) => !v);
      if (key === 'grid') setShowGrid((v) => !v);
      if (key === 'labels') setShowLabels((v) => !v);
      if (key === 'sanskrit') setShowSanskrit((v) => !v);
      if (key === 'cardinals') setShowCardinals((v) => !v);
      if (key === 'bodies') setShowBodies((v) => !v);
    },
    []
  );

  const handlePreset = (p: ClaimPreset) => {
    setYear(p.year);
    setMonth(p.month);
    setDay(p.day);
    setHourUtc(p.hour_utc);
    setLat(p.lat);
    setLon(p.lon);
    setCenterRa(p.center_ra);
    setCenterDec(p.center_dec);
    setFovDeg(p.fov_deg);
    setHighlightedNames(p.highlights);
    setSelectedStarId(null);
  };

  const handlePickStar = (picked: Partial<StarRecord> & { id: number; name: string; mag: number }) => {
    const match = stars.find((s) => s.id === picked.id);
    if (match) {
      setCenterRa(match.ra);
      setCenterDec(match.dec);
      setSelectedStarId(match.id);
      setHighlightedNames([match.name || match.sanskrit || `HIP ${match.hip}`]);
      if (fovDeg > 45) setFovDeg(35);
    }
  };

  return (
    <div className="relative h-screen w-screen overflow-hidden bg-[#050912]">
      <SkyCanvas
        stars={stars}
        bodies={sky?.bodies ?? []}
        constellations={constellations}
        cardinals={sky?.cardinals ?? []}
        centerRa={centerRa}
        centerDec={centerDec}
        fovDeg={fovDeg}
        showConstellations={showConstellations}
        showGrid={showGrid}
        showLabels={showLabels}
        showSanskrit={showSanskrit}
        showCardinals={showCardinals}
        showBodies={showBodies}
        highlightedIds={highlightedIds}
        selectedStarId={selectedStarId}
        onCenterChange={(ra, dec) => {
          setCenterRa(ra);
          setCenterDec(dec);
        }}
        onFovChange={setFovDeg}
        onSelectStar={(s) => setSelectedStarId(s ? s.id : null)}
      />

      <ControlBar
        year={year}
        fovDeg={fovDeg}
        lat={lat}
        lon={lon}
        loading={loading}
        wsConnected={wsConnected}
        showConstellations={showConstellations}
        showGrid={showGrid}
        showLabels={showLabels}
        showSanskrit={showSanskrit}
        showCardinals={showCardinals}
        showBodies={showBodies}
        onYearChange={setYear}
        onLatLonChange={(nLat, nLon) => {
          setLat(nLat);
          setLon(nLon);
        }}
        onToggle={handleToggle}
        onPickStar={handlePickStar}
      />

      {selectedStar && (
        <Inspector
          star={selectedStar}
          meta={sky?.meta ?? null}
          year={year}
          month={month}
          day={day}
          hourUtc={hourUtc}
          lat={lat}
          lon={lon}
          onClose={() => setSelectedStarId(null)}
        />
      )}

      <PresetsBar presets={presets} activeYear={year} onSelect={handlePreset} />

      {/* Bottom-right telemetry pill */}
      {sky && (
        <div className="pointer-events-none fixed bottom-3 right-3 z-20 hidden md:flex items-center gap-2 rounded-xl border border-slate-700/60 bg-slate-950/75 px-3 py-1.5 text-[11px] font-mono text-slate-400 backdrop-blur-md">
          <span>{sky.star_count.toLocaleString()} stars</span>
          <span>·</span>
          <span className="text-emerald-400">{sky.meta.precession_model}</span>
          <span>·</span>
          <span>ε {sky.meta.obliquity_deg.toFixed(2)}°</span>
        </div>
      )}

      {toast && (
        <div className="pointer-events-none fixed top-20 left-1/2 -translate-x-1/2 z-30 rounded-lg border border-sky-500/40 bg-slate-950/90 px-4 py-2 text-xs text-sky-200 shadow-2xl backdrop-blur-md">
          {toast}
        </div>
      )}
    </div>
  );
}
