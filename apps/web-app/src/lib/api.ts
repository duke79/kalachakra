import type { CatalogMetaResponse, CompareStarsResponse, SkyResponse, StarRecord } from '@planetarium/shared-types';

export async function fetchCatalogMeta(): Promise<CatalogMetaResponse> {
  const res = await fetch('/api/catalog/meta');
  if (!res.ok) throw new Error(`Failed to fetch catalog meta: ${res.status}`);
  return res.json();
}

export async function fetchSky(params: {
  year: number;
  month: number;
  day: number;
  hour_utc: number;
  lat: number;
  lon: number;
  mag_limit?: number;
}): Promise<SkyResponse> {
  const qs = new URLSearchParams({
    year: String(params.year),
    month: String(params.month),
    day: String(params.day),
    hour_utc: String(params.hour_utc),
    lat: String(params.lat),
    lon: String(params.lon),
    mag_limit: String(params.mag_limit ?? 6.5),
  });
  const res = await fetch(`/api/sky?${qs.toString()}`);
  if (!res.ok) throw new Error(`Failed to fetch sky: ${res.status}`);
  return res.json();
}

export async function searchStars(q: string): Promise<Array<Partial<StarRecord> & { id: number; name: string; mag: number }>> {
  const res = await fetch(`/api/search?q=${encodeURIComponent(q)}&limit=12`);
  if (!res.ok) throw new Error(`Search failed: ${res.status}`);
  const data = await res.json();
  return data.results;
}

export async function compareTwoStars(params: {
  a: string;
  b: string;
  year: number;
  month: number;
  day: number;
  hour_utc: number;
  lat: number;
  lon: number;
}): Promise<CompareStarsResponse> {
  const qs = new URLSearchParams({
    a: params.a,
    b: params.b,
    year: String(params.year),
    month: String(params.month),
    day: String(params.day),
    hour_utc: String(params.hour_utc),
    lat: String(params.lat),
    lon: String(params.lon),
  });
  const res = await fetch(`/api/compare?${qs.toString()}`);
  if (!res.ok) throw new Error(`Compare failed: ${res.status}`);
  return res.json();
}
