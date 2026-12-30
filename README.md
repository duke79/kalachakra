# Deep-Time Planetarium & Claim Verifier

A local full-sky interactive planetarium web app, REST API, and **MCP Streamable HTTP server** built to inspect the night sky across millennia—and objectively test historical archaeoastronomy claims (such as those of Nilesh Nilkanth Oak) with reproducible math.

## Features

- **Full-Sky Interactive Browser UI (`apps/web-app/`):** React + TypeScript + Vite + Tailwind CSS Canvas 2D stereographic dome with pan/zoom, magnitude & `B-V` color scaling, 89 IAU constellations, Sun/Moon/planets/Rahu/Ketu, Western & Sanskrit/Vedic star labels, deep-time year scrubber (`BCE` / `CE`), click-to-inspect star panel, and pairwise star comparison.
- **High-Precision Long-Term Star Engine (`apps/api/sky_server/core/`):**
  - **8,920 bright stars** (`mag ≤ 6.5` + Vedic/Sanskrit aliases) with 3D proper motion propagation (`distance + pmRA + pmDec + radial velocity`).
  - **Vondrák, Capitaine & Wallace (2011, 2012 Corrigendum)** long-term precession & obliquity (official ERFA/SOFA coefficients, valid across **±200,000 years**).
  - **Espenak–Meeus ΔT** polynomial fit with explicit uncertainty metadata.
- **Solar System & Panchang (Phase 2):** Pure-NumPy ephemeris for Sun, Moon, Mercury–Saturn, and lunar nodes (Rahu/Ketu) with retrograde flags, conjunction scans, syzygy/node eclipse detection, and tithi/nakshatra lookup.
- **13 MCP Tools over HTTP (`/mcp/`):** Enables AI agents to resolve Sanskrit/Western star aliases, run multi-millennia sweeps, render SVG sky snapshots, and drive the open browser UI live over WebSocket (`/ws`).

---

## Project Structure

Matches the monorepo `apps/` & `packages/` NPM Workspaces standard:

```text
planetarium.project/
├── package.json                    # Workspaces: ["apps/*", "packages/*"] + delegated scripts
├── .vscode/tasks.json              # VS Code dev / build / test tasks
├── apps/
│   ├── api/                        # Python FastAPI + FastMCP + NumPy backend
│   │   ├── pyproject.toml          # uv-managed dependencies
│   │   ├── sky_server/
│   │   │   ├── main.py             # FastAPI app: /, /api/*, /mcp/, /ws
│   │   │   ├── mcp_tools.py        # 13 MCP tools (Streamable HTTP)
│   │   │   ├── render_svg.py       # Server-side stereographic SVG snapshot renderer
│   │   │   ├── ws.py               # WebSocket live sync manager
│   │   │   └── core/
│   │   │       ├── time.py         # Astronomical/BCE dates, JD, ΔT, GMST/LST
│   │   │       ├── precession.py   # Vondrák 2011 precession & obliquity
│   │   │       ├── catalog.py      # Star catalog, constellations, Sanskrit/Western aliases
│   │   │       ├── geometry.py     # 3D proper motion, coordinate transforms, cardinal points
│   │   │       ├── analysis.py     # Leading-window, pole-star & solstice/equinox sweeps
│   │   │       └── ephemeris.py    # Sun, Moon, planets, Rahu/Ketu, eclipses, panchang
│   │   └── tests/
│   │       └── test_benchmarks.py  # Automated astronomical benchmark tests
│   └── web-app/                    # React + TypeScript + Vite + Tailwind CSS viewer
├── packages/
│   └── shared-types/               # Shared TypeScript DTOs & contracts
├── data/
│   ├── stars.json                  # Compact catalog (8,920 stars)
│   ├── constellations.json         # 89 IAU stick-figure constellations
│   └── aliases.json                # Western ↔ Sanskrit / Nakshatra mappings
└── scripts/
    └── build_catalog.py            # Fetches & builds data/stars.json and constellations.json
```

---

## Quick Start

### Run the full app (UI + API + WebSocket + MCP on port `8000`)
```bash
npm run dev:api
```
Then open **`http://localhost:8000`**.

### Frontend dev mode (with HMR, proxied to `:8000`)
```bash
npm run dev:web
```

### Build frontend production bundle
```bash
npm run build:web
```

### Run astronomical benchmark tests
```bash
npm run test:api
```

### Rebuild the star & constellation catalog (optional)
```bash
npm run catalog:build
```

---

## MCP Server (`http://127.0.0.1:8000/mcp/`)

All tools use **astronomical year numbering** (`0 = 1 BCE`, `-5560 = 5561 BCE`, `-12208 = 12209 BCE`) and echo both formats in their JSON output alongside the active model and ΔT uncertainty notes.

| Tool | Purpose |
| :--- | :--- |
| `resolve_star` | Resolve Western, Sanskrit/Vedic, Bayer, or HIP names |
| `get_star_position` | J2000 & of-date RA/Dec, ecliptic coords, optional Alt/Az |
| `get_cardinal_points` | North/South Celestial Poles, equinoxes, solstices + nearest bright stars |
| `compare_stars` | Pairwise separation, ΔRA, ΔDec, rising & culmination order |
| `find_leading_window` | Sweep millennia for ranges where `star_a` leads `star_b` (`ra`, `ecliptic_lon`, `rising_order`, `culmination_order`, `dec`) |
| `get_pole_star_history` | Closest bright stars to NCP/SCP over time |
| `find_equinox_solstice_alignment` | Find when an equinox/solstice aligns with a star's ecliptic longitude |
| `render_sky_snapshot` | Generate a stereographic SVG sky chart for visual inspection |
| `set_sky_view` | Push live view & highlight updates to the open browser tab via `/ws` |
| `get_planet_position` | Sun, Moon, Mercury–Saturn, Rahu/Ketu position + retrograde flag |
| `find_conjunctions` | Scan for close approaches between a planet/Sun/Moon and a star or body |
| `find_eclipses` | Detect solar/lunar eclipses and short-interval pairs (`≤ 16` days) |
| `get_panchang` | Approximate tithi, paksha, moon/sun nakshatra, and ecliptic longitudes |

---

## Hits & Misses: Testing Nilesh Oak's Claims

The table below summarizes what this project's engine actually computed when testing commonly cited astronomical claims from Nilesh Nilkanth Oak's *Mahabharata* (`5561 BCE`) and *Ramayana* (`12,209 BCE`) chronologies.

> **Important framing:** Astronomical feasibility only tests whether a sky configuration *could* occur. Whether an ancient Sanskrit verse literally describes that exact geometric relation (vs. poetic imagery or a different definition) is a separate linguistic and historical question.

### Hits (Astronomically Confirmed)

| Claim | Oak's Value | Engine Result | Status |
| :--- | :--- | :--- | :--- |
| **Arundhati (Alcor) leads Vasishtha (Mizar) in RA** | `11,091 BCE – 4,508 BCE` | **`11,087 BCE – 4,508 BCE`** (`ΔRA = −0.139°` in `5561 BCE`; Mizar leads in `3102 BCE`, `1478 BCE`, and `2026 CE`) | **Hit** — matches to within 4 years on the start and exact year on the end |
| **Vega (*Abhijit*) near the North Celestial Pole (~`12,209 BCE`)** | Pole star era | **`3.59°`** from NCP in `12,209 BCE` (`3.46°` at closest approach in `12,000 BCE`, vs. `51.19°` today) | **Hit** — astronomically accurate |
| **Late `5561 BCE` eclipse season** | Short-interval eclipse pair | Three eclipses **`14.8` days apart**: `-5560-10-18` (solar), `-5560-11-02` (lunar), `-5560-11-17` (solar) | **Hit (with ΔT caveat)** — local visibility at Kurukshetra depends heavily on `ΔT` uncertainty |

### Misses & Caveats

| Claim | Engine Result | Notes |
| :--- | :--- | :--- |
| **Winter Solstice at *Pushya* (δ Cancri) in `12,209 BCE`** | Off by **`~24°`** (`Pushya` at `293.99°` vs. solstice at `270.00°`) | **Clear miss** under Vondrák 2011 (arcsecond accuracy). Exact crossing was **`13,955 BCE`** (~1,750 years earlier). |
| **Arundhati leads Vasishtha in *ecliptic longitude*** | **Never** occurs across `15,000 BCE – 2,500 CE` | Only **RA (meridian crossing)** yields the `11,087–4,508 BCE` window. |
| **Arundhati leads Vasishtha in *rising order* (`5561 BCE`, Kurukshetra)** | Both stars are **circumpolar** (`Dec ~72.6°` at `29.97° N`) | They never rise or set at Kurukshetra in that era. |
| **Saturn physically near *Rohini* (Aldebaran) in `5561 BCE`** | Saturn at **`96.45°`**, Rohini at **`325.61°`** (**`~131°` apart**) | **Clear miss** for physical proximity in `5561 BCE` (Saturn sits near *Spica/Chitra* instead). Saturn passes within `~3–4°` of Rohini every **~29.5 years** (`5600`, `5571`, `5541`, `5512`, `3096`, `1476 BCE`). |
| **Jupiter near *Rohini* or *Shravana* (`5564–5559 BCE`)** | No pass within `20°` in that window | Provisional under Keplerian model (see modeling note below). |

### Key Takeaway
Individually, many of these markers are easy to satisfy (e.g., Saturn passes Rohini every ~29.5 years, and Arundhati leads Vasishtha in RA across a **6,580-year** window). The hard part is locking every textual clue into a **single year** simultaneously without forcing interpretations or dropping mismatches.

---

## Accuracy & Modeling Notes

- **Stars & Precession (`precession.py`, `geometry.py`):** Uses **Vondrák, Capitaine & Wallace (2011, 2012 Corrigendum)** from ERFA/SOFA—accurate to a few arcseconds across the entire historical period and valid to **±200,000 years**.
- **Solar System (`ephemeris.py`):** Uses pure-NumPy Standish/JPL long-term Keplerian elements + truncated ELP2000-82 Moon (fast, zero multi-GB downloads). Verified against J2000.0 to within `~0.1°–0.3°`, though rated primarily for `±3,000` years. At `5561 BCE` or `12,209 BCE`, outer-planet longitudes can drift by several degrees; cross-check definitive planetary conjunctions and local eclipse totality paths against **JPL DE431/DE441**.
- **ΔT (Earth rotation slowdown):** Over millennia, rotational phase uncertainty grows rapidly, so local Alt/Az and exact eclipse paths carry growing uncertainty even when celestial coordinates are precise.
- **Calendar convention:** Astronomical year numbering is used consistently (`0 = 1 BCE`, `-5560 = 5561 BCE`, `-12208 = 12209 BCE`).
