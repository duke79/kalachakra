export interface StarRecord {
  id: number;
  hip?: number | null;
  name?: string | null;
  bayer?: string | null;
  con?: string | null;
  sanskrit?: string | null;
  mag: number;
  bv: number;
  ra: number; // degrees, of-date
  dec: number; // degrees, of-date
  ra_j2000: number; // degrees, ICRS J2000
  dec_j2000: number; // degrees, ICRS J2000
  elon?: number; // degrees, ecliptic longitude of-date
  elat?: number; // degrees, ecliptic latitude of-date
  alt?: number | null; // degrees, horizontal altitude
  az?: number | null; // degrees, horizontal azimuth (N=0, E=90)
  aliases?: string[];
}

export interface CardinalPoint {
  key: 'ncp' | 'scp' | 'vernal_equinox' | 'summer_solstice' | 'autumnal_equinox' | 'winter_solstice';
  label: string;
  ra: number;
  dec: number;
  elon?: number;
  alt?: number | null;
  az?: number | null;
  nearest_star?: {
    id: number;
    name: string;
    sanskrit?: string | null;
    mag: number;
    separation_deg: number;
  } | null;
}

export interface ConstellationLine {
  id: string;
  name: string;
  segments: Array<[number, number]>; // pairs of star IDs
  label_ra?: number;
  label_dec?: number;
}

export interface TimeMetadata {
  astronomical_year: number;
  historical_label: string;
  month: number;
  day: number;
  hour_utc: number;
  julian_date_ut: number;
  julian_date_tt: number;
  delta_t_seconds: number;
  delta_t_uncertainty_seconds: number;
  precession_model: string;
  obliquity_deg: number;
  lst_deg?: number | null;
  observer?: {
    lat: number;
    lon: number;
  } | null;
  notes: string[];
}

export interface SolarBodyRecord {
  key: string;
  name: string;
  sanskrit: string;
  color: string;
  mag: number;
  ra: number;
  dec: number;
  elon: number;
  elat: number;
  dist_au: number;
  alt?: number | null;
  az?: number | null;
}

export interface SkyResponse {
  meta: TimeMetadata;
  stars: StarRecord[];
  bodies?: SolarBodyRecord[];
  cardinals: CardinalPoint[];
  star_count: number;
}

export interface CatalogMetaResponse {
  star_count: number;
  constellations: ConstellationLine[];
  presets: ClaimPreset[];
  aliases: Record<string, AliasEntry>;
}

export interface AliasEntry {
  hip: number;
  western: string;
  sanskrit?: string | null;
  nakshatra?: string | null;
  extra?: string[];
}

export interface ClaimPreset {
  id: string;
  title: string;
  description: string;
  year: number;
  month: number;
  day: number;
  hour_utc: number;
  lat: number;
  lon: number;
  center_ra: number;
  center_dec: number;
  fov_deg: number;
  highlights: string[];
}

export interface CompareStarsResponse {
  meta: TimeMetadata;
  star_a: StarRecord;
  star_b: StarRecord;
  angular_separation_deg: number;
  angular_separation_arcmin: number;
  delta_ra_deg: number;
  delta_dec_deg: number;
  delta_elon_deg: number;
  position_angle_deg: number;
  ra_leader: string;
  ecliptic_leader: string;
  rising_order?: {
    star_a_rise_lst_deg: number | null;
    star_b_rise_lst_deg: number | null;
    leader: string | null;
    note: string;
  } | null;
  culmination_order?: {
    leader: string;
    note: string;
  } | null;
}

export interface WsViewCommand {
  type: 'set_view';
  year?: number;
  month?: number;
  day?: number;
  hour_utc?: number;
  lat?: number;
  lon?: number;
  center_ra?: number;
  center_dec?: number;
  fov_deg?: number;
  highlights?: string[];
  note?: string;
}
