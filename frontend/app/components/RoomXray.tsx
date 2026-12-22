"use client";

import { type PointerEvent, useEffect, useRef, useState } from "react";

import {
  type AirExchange,
  type RoomReport,
  type RoomSample,
  eventNames,
  formatClock,
  signed,
  splitAtGaps,
} from "../lib/room";

type TemperatureUnit = "C" | "F";

const refreshMs = 30000;
const chartHeight = 250;
const margin = { top: 34, right: 24, bottom: 26, left: 34 };

function useRoomReport(source: string | null) {
  const [report, setReport] = useState<RoomReport | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;

    async function load() {
      try {
        const query = source ? `?source=${encodeURIComponent(source)}` : "";
        const response = await fetch(`/api/room${query}`, { cache: "no-store" });
        if (!response.ok) {
          throw new Error(`Request failed with ${response.status}`);
        }
        const next = (await response.json()) as RoomReport;
        if (active) {
          setReport(next);
          setFailed(false);
        }
      } catch {
        if (active) {
          setFailed(true);
        }
      }
    }

    load();
    const interval = window.setInterval(load, refreshMs);
    return () => {
      active = false;
      window.clearInterval(interval);
    };
  }, [source]);

  return { report, failed };
}

function hourTicks(start: number, end: number, count: number): number[] {
  const hour = 3600 * 1000;
  const step = [1, 2, 3, 4, 6, 12, 24].find((h) => (end - start) / (h * hour) <= count) ?? 24;
  const first = new Date(start);
  first.setHours(Math.ceil((first.getHours() + first.getMinutes() / 60) / step) * step, 0, 0, 0);
  const ticks = [];
  for (let at = first.getTime(); at <= end; at += step * hour) {
    ticks.push(at);
  }
  return ticks;
}

function WaterChart({ report, unit }: { report: RoomReport; unit: TemperatureUnit }) {
  const frame = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [hovered, setHovered] = useState<RoomSample | null>(null);

  useEffect(() => {
    if (!frame.current) {
      return;
    }
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(frame.current);
    return () => observer.disconnect();
  }, []);

  const { samples, events, decays } = report;
  const start = Date.parse(samples[0].at);
  const end = Math.max(Date.parse(samples[samples.length - 1].at), start + 60000);
  const water = samples.map((sample) => sample.water);
  const low = Math.floor(Math.min(...water) - 0.5);
  const high = Math.ceil(Math.max(...water) + 0.5);
  const right = width - margin.right;
  const bottom = chartHeight - margin.bottom;
  const x = (at: string | number) =>
    margin.left + ((new Date(at).getTime() - start) / (end - start)) * (right - margin.left);
  const y = (value: number) => bottom - ((value - low) / (high - low)) * (bottom - margin.top);
  const path = (points: { at: string; water: number }[]) =>
    points
      .map((point, i) => `${i ? "L" : "M"}${x(point.at).toFixed(1)} ${y(point.water).toFixed(1)}`)
      .join("");
  const yStep = Math.max(1, Math.ceil((high - low) / 5));
  const yTicks = Array.from({ length: Math.floor((high - low) / yStep) + 1 }, (_, i) => low + i * yStep);

  function onMove(event: PointerEvent<SVGSVGElement>) {
    const left = event.currentTarget.getBoundingClientRect().left;
    const at = start + ((event.clientX - left - margin.left) / (right - margin.left)) * (end - start);
    setHovered(
      samples.reduce((best, sample) =>
        Math.abs(Date.parse(sample.at) - at) < Math.abs(Date.parse(best.at) - at) ? sample : best,
      ),
    );
  }

  const temp = (celsius: number) => (unit === "C" ? celsius : (celsius * 9) / 5 + 32).toFixed(1);

  return (
    <div className="water-chart" ref={frame}>
      {width > 0 && (
        <svg
          width={width}
          height={chartHeight}
          role="img"
          aria-label={`Water in the air over time, between ${low} and ${high} grams per cubic metre. Numbered events are listed below the chart.`}
          onPointerMove={onMove}
          onPointerLeave={() => setHovered(null)}
        >
          {yTicks.map((tick) => (
            <g key={tick}>
              <path className="grid-line" d={`M${margin.left} ${y(tick)}H${right}`} />
              <text className="tick" x={margin.left - 8} y={y(tick) + 4} textAnchor="end">
                {tick}
              </text>
            </g>
          ))}
          {hourTicks(start, end, width / 90).map((tick) => (
            <text className="tick" key={tick} x={x(tick)} y={chartHeight - 6} textAnchor="middle">
              {new Intl.DateTimeFormat("en", { hour: "numeric" }).format(tick)}
            </text>
          ))}
          {events.map((event, i) => {
            const from = x(event.start);
            const wide = Math.max(x(event.end) - from, 3);
            return (
              <g key={event.start}>
                <rect className="event-band" x={from} y={margin.top - 6} width={wide} height={bottom - margin.top + 6} />
                <circle className="event-dot" cx={from + wide / 2} cy={16} r={10} />
                <text className="event-number" x={from + wide / 2} y={20} textAnchor="middle">
                  {i + 1}
                </text>
              </g>
            );
          })}
          {splitAtGaps(samples).map((run) => (
            <path className="water-line" key={run[0].at} d={path(run)} />
          ))}
          {decays.map((decay) => (
            <path className="fit-line" key={decay.curve[0].at} d={path(decay.curve)} />
          ))}
          {hovered && (
            <g>
              <path className="crosshair" d={`M${x(hovered.at)} ${margin.top - 6}V${bottom}`} />
              <circle className="hover-dot" cx={x(hovered.at)} cy={y(hovered.water)} r={5} />
            </g>
          )}
        </svg>
      )}
      {hovered && (
        <div
          className="chart-tip"
          style={{ left: Math.min(Math.max(x(hovered.at), 80), width - 80), top: margin.top }}
        >
          <strong>{hovered.water.toFixed(1)} g/m³</strong>
          <span>
            {temp(hovered.temp_c)} °{unit}, {hovered.humidity.toFixed(0)}% RH
          </span>
          <span>{formatClock(hovered.at)}</span>
        </div>
      )}
    </div>
  );
}

function RateCard({ title, exchange, hint }: { title: string; exchange: AirExchange | null; hint: string }) {
  return (
    <div className="rate">
      <p>{title}</p>
      {exchange ? (
        <>
          <strong>
            {exchange.rate.toFixed(1)} <small>air changes per hour</small>
          </strong>
          <span>
            Half the air replaced in {Math.round(exchange.half_life_minutes)} min. 95% range{" "}
            {exchange.low.toFixed(1)} to {exchange.high.toFixed(1)}.
          </span>
        </>
      ) : (
        <>
          <strong className="unknown">Not measured yet</strong>
          <span>{hint}</span>
        </>
      )}
    </div>
  );
}

export default function RoomXray({ unit }: { unit: TemperatureUnit }) {
  const [source, setSource] = useState<string | null>(null);
  const { report, failed } = useRoomReport(source);
  const degrees = (celsius: number) => signed(unit === "C" ? celsius : (celsius * 9) / 5);

  return (
    <section className="panel xray" aria-label="Room X-ray">
      <div className="panel-header">
        <div>
          <p className="eyebrow">Room X-ray</p>
          <h2>How fast this room swaps its air</h2>
        </div>
        {report && report.sources.length > 0 && (
          <label className="source-picker">
            Sensor
            <select value={report.source ?? ""} onChange={(event) => setSource(event.target.value)}>
              {report.sources.map((name) => (
                <option key={name}>{name}</option>
              ))}
            </select>
          </label>
        )}
      </div>

      {!report && (
        <p className="xray-empty" role="status">
          {failed ? "The backend is not answering. Start it and this panel fills in by itself." : "Looking at the last 24 hours..."}
        </p>
      )}

      {report && report.samples.length === 0 && (
        <p className="xray-empty">
          No readings in the last 24 hours. Start the sensor or the emulator, or load a simulated day
          with <code>python -m tools.seed_demo</code>.
        </p>
      )}

      {report && report.samples.length > 0 && (
        <>
          <div className="rates">
            <RateCard
              title="Room closed"
              exchange={report.closed}
              hint="Take a shower, cook or boil a kettle nearby, then leave the room alone for an hour."
            />
            <RateCard
              title="Outside air let in"
              exchange={report.airing}
              hint="Open a window for 20 minutes or more on a day that is cooler and drier outside."
            />
          </div>
          <div className="chart-caption">
            <h3>Water in the air, g/m³</h3>
            {report.decays.length > 0 && (
              <div className="legend">
                <span><i className="humidity-key" />Measured</span>
                <span><i className="fit-key" />Fitted decay</span>
              </div>
            )}
          </div>
          <WaterChart report={report} unit={unit} />
          {report.events.length > 0 ? (
            <ol className="event-list">
              {report.events.map((event, i) => (
                <li key={event.start}>
                  <b aria-hidden="true">{i + 1}</b>
                  <div>
                    <strong>{eventNames[event.kind]}</strong>
                    <span>{formatClock(event.start)}</span>
                    <span>
                      {signed(event.water_change)} g/m³, {degrees(event.temp_change)} °{unit}
                    </span>
                  </div>
                </li>
              ))}
            </ol>
          ) : (
            <p className="xray-empty">Nothing has disturbed this room yet.</p>
          )}
          <p className="xray-note">
            Walls and fabrics absorb water too, so the closed-room figure tends to read high.
          </p>
        </>
      )}
    </section>
  );
}
