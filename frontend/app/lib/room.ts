export type RoomSample = { at: string; temp_c: number; humidity: number; water: number };

export type RoomEvent = {
  kind: "moisture" | "airing" | "heating";
  start: string;
  end: string;
  temp_change: number;
  water_change: number;
};

export type RoomDecay = {
  condition: "closed" | "airing";
  rate: number;
  curve: { at: string; water: number }[];
};

export type AirExchange = {
  rate: number;
  low: number;
  high: number;
  half_life_minutes: number;
  measurements: number;
};

export type RoomReport = {
  source: string | null;
  sources: string[];
  samples: RoomSample[];
  events: RoomEvent[];
  decays: RoomDecay[];
  closed: AirExchange | null;
  airing: AirExchange | null;
};

export const eventNames: Record<RoomEvent["kind"], string> = {
  moisture: "Water added",
  airing: "Outside air let in",
  heating: "Room warmed up",
};

export function signed(value: number, digits = 1): string {
  return `${value < 0 ? "−" : "+"}${Math.abs(value).toFixed(digits)}`;
}

export function formatClock(value: string | number): string {
  return new Intl.DateTimeFormat("en", { hour: "numeric", minute: "2-digit" }).format(
    new Date(value),
  );
}

/** Break the line wherever the sensor was silent, instead of drawing across the gap. */
export function splitAtGaps(samples: RoomSample[], maxGapMs = 10 * 60 * 1000): RoomSample[][] {
  const runs: RoomSample[][] = [];
  let previous = -Infinity;
  for (const sample of samples) {
    const at = Date.parse(sample.at);
    if (at - previous > maxGapMs) {
      runs.push([]);
    }
    runs[runs.length - 1].push(sample);
    previous = at;
  }
  return runs;
}
