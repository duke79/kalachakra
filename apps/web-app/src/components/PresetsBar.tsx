import type { ClaimPreset } from '@planetarium/shared-types';

interface PresetsBarProps {
  presets: ClaimPreset[];
  activeYear: number;
  onSelect: (preset: ClaimPreset) => void;
}

export function PresetsBar({ presets, activeYear, onSelect }: PresetsBarProps) {
  if (presets.length === 0) return null;

  return (
    <div className="pointer-events-auto fixed bottom-3 left-3 z-20 flex flex-wrap items-center gap-1.5 rounded-xl border border-slate-700/60 bg-slate-950/80 p-1.5 backdrop-blur-md shadow-xl">
      <span className="px-2 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
        Presets
      </span>
      {presets.map((p) => {
        const isActive = p.year === activeYear;
        return (
          <button
            key={p.id}
            onClick={() => onSelect(p)}
            title={p.description}
            className={`rounded-lg px-2.5 py-1 text-xs transition-colors ${
              isActive
                ? 'bg-amber-500/20 text-amber-200 border border-amber-500/40'
                : 'text-slate-300 border border-transparent hover:bg-slate-800/80 hover:text-white'
            }`}
          >
            {p.title}
          </button>
        );
      })}
    </div>
  );
}
