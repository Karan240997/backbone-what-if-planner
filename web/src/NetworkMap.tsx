import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { geoEquirectangular, geoGraticule10, geoPath } from 'd3-geo';
import type { FeatureCollection, Geometry, LineString } from 'geojson';
import { Compass, Maximize, Minus, Plus } from 'lucide-react';
import { feature } from 'topojson-client';
import type { GeometryCollection, Topology as TopoJson } from 'topojson-specification';
import atlas from 'world-atlas/land-110m.json';
import type { CapacityPlan, Link, Run, Topology } from './api';
import { date, gbps, number, percent, signed, title } from './format';

const WIDTH = 960;
const HEIGHT = 460;
// Move the map seam to 50°E so both trans-Pacific cable arcs are continuous.
const projection = geoEquirectangular().rotate([130, 0]).scale(WIDTH / (2 * Math.PI)).translate([WIDTH / 2, HEIGHT / 2 + 37]);
const path = geoPath(projection);
const map = atlas as unknown as TopoJson<{ land: GeometryCollection }>;
const land = path(feature(map, map.objects.land) as FeatureCollection<Geometry>) ?? '';
const grid = path(geoGraticule10()) ?? '';
const labels: Record<string, [number, number]> = {
  SEA: [17, -17], SJC: [-12, 20], ORD: [6, -21], IAD: [18, 14],
  DUB: [-18, -21], LHR: [-19, 16], AMS: [16, -20], FRA: [19, 13],
  ICN: [-16, -14], NRT: [15, -2], SIN: [-13, 19], SYD: [15, 12],
};

interface Props {
  topology: Topology;
  plans: CapacityPlan[];
  selected: string | null;
  failuresIncluded: boolean;
  selectLink: (id: string) => void;
  thresholds?: { normal: number; failure: number };
  run?: Run;
  initialFailure?: string;
  initialEpisode?: string;
}

interface Snapshot {
  links: Record<string, { active: boolean; load_gbps: number; utilization: number | null }>;
  stranded_gbps: number;
  utilization_limit: number;
  active_start_at?: string;
  active_end_at?: string;
}

async function loadSnapshot(runId: string, failureId: string, offset: number, episode?: string): Promise<Snapshot> {
  const params = new URLSearchParams({ month_offset: String(offset) });
  if (episode) params.set('episode_id', episode);
  const response = await fetch(`/api/runs/${runId}/failures/${encodeURIComponent(failureId)}?${params}`);
  if (!response.ok) throw new Error(`Unable to load this case (HTTP ${response.status}).`);
  return response.json() as Promise<Snapshot>;
}

function monthOffset(start: string, target: string) {
  const [year, month] = start.split('-').map(Number);
  const [year2, month2] = target.slice(0, 7).split('-').map(Number);
  return (year2 - year) * 12 + month2 - month;
}

function monthLabel(start: string, offset: number) {
  const [year, month] = start.split('-').map(Number);
  return date(new Date(Date.UTC(year, month - 1 + offset, 1)).toISOString().slice(0, 10));
}

export function NetworkMap({ topology, plans, selected, selectLink, thresholds, failuresIncluded, run, initialFailure, initialEpisode }: Props) {
  const [kind, setKind] = useState('all');
  const [region, setRegion] = useState('all');
  const [preferredMode, setMode] = useState<'failure' | 'normal' | 'case'>(initialFailure || initialEpisode ? 'case' : 'failure');
  const [failureId, setFailureId] = useState(initialFailure ?? 'normal');
  const [episodeId, setEpisodeId] = useState(initialEpisode ?? '');
  const [offset, setOffset] = useState(initialFailure ? 35 : 0);
  const inspectedRun = preferredMode === 'case' ? run : undefined;
  const mode = inspectedRun ? 'case' : failuresIncluded && preferredMode !== 'normal' ? 'failure' : 'normal';
  const [camera, setCamera] = useState({ zoom: 1, x: WIDTH / 2, y: HEIGHT / 2 });
  const [hover, setHover] = useState<string | null>(null);
  const planById = useMemo(() => new Map(plans.map(row => [row.link_id, row])), [plans]);
  const byId = useMemo(() => new Map(topology.sites.map(site => [site.id, site])), [topology]);
  const regions = useMemo(() => [...new Set(topology.sites.map(site => site.region))].sort(), [topology]);
  const kinds = useMemo(() => [...new Set(topology.links.map(link => link.kind))].sort(), [topology]);
  const selectedFailure = run?.failures.some(item => item.id === failureId) ? failureId : 'normal';
  const episode = inspectedRun?.episodes?.find(item => item.id === episodeId);
  const caseOffset = inspectedRun ? Math.min(episode ? Math.max(0, monthOffset(inspectedRun.start_month, episode.start_at)) : offset, inspectedRun.horizon_months - 1) : 0;
  const snapshot = useQuery({
    queryKey: ['run-failure', inspectedRun?.id, selectedFailure, caseOffset, episode?.id],
    queryFn: () => loadSnapshot(inspectedRun!.id, selectedFailure, caseOffset, episode?.id),
    enabled: Boolean(inspectedRun),
  });
  // Use the same month and launch window for both loads so the inspector isolates the failure effect.
  const normalSnapshot = useQuery({
    queryKey: ['run-failure', inspectedRun?.id, 'normal', caseOffset, episode?.id],
    queryFn: () => loadSnapshot(inspectedRun!.id, 'normal', caseOffset, episode?.id),
    enabled: Boolean(inspectedRun) && selectedFailure !== 'normal' && Boolean(selected),
  });
  const normalLimit = thresholds?.normal ?? 0.7;
  const failureLimit = thresholds?.failure ?? 0.9;
  const threshold = mode === 'case'
    ? snapshot.data?.utilization_limit ?? (selectedFailure === 'normal' ? normalLimit : failureLimit)
    : mode === 'normal' ? normalLimit : failureLimit;
  const utilization = (id: string) => {
    if (mode === 'case') return snapshot.data?.links[id]?.utilization;
    const row = planById.get(id);
    return mode === 'failure' ? row?.failure_peak_utilization : row?.normal_peak_utilization;
  };
  const visible = topology.links.filter(link => (kind === 'all' || link.kind === kind) && (region === 'all' || [link.source, link.target].some(id => byId.get(id)?.region === region)));
  // One map stroke can represent both directions of a physical circuit. The selected link ID keeps the direction.
  const circuits = new Map<string, Link[]>();
  visible.forEach(link => {
    const key = link.physical_id || link.id;
    const current = circuits.get(key) ?? [];
    current.push(link);
    circuits.set(key, current);
  });
  const startX = camera.x - WIDTH / camera.zoom / 2;
  const startY = camera.y - HEIGHT / camera.zoom / 2;
  const active = topology.links.find(link => link.id === (hover ?? selected));
  const activeUtil = active && utilization(active.id);
  const chosen = topology.links.find(link => link.id === selected);
  const caseLink = chosen && mode === 'case' ? snapshot.data?.links[chosen.id] : undefined;
  const normalLink = selectedFailure === 'normal' ? caseLink : chosen && normalSnapshot.data?.links[chosen.id];
  const headroom = chosen && caseLink?.active ? threshold * chosen.capacity_gbps - caseLink.load_gbps : 0;
  const setZoom = (delta: number) => setCamera(current => ({ ...current, zoom: Math.max(1, Math.min(3, current.zoom + delta)) }));
  const filterRegion = (value: string) => {
    setRegion(value);
    if (value === 'all') {
      setCamera({ zoom: 1, x: WIDTH / 2, y: HEIGHT / 2 });
      return;
    }
    const sites = topology.sites.filter(site => site.region === value);
    const lon = sites.reduce((sum, site) => sum + site.lon, 0) / sites.length;
    const lat = sites.reduce((sum, site) => sum + site.lat, 0) / sites.length;
    const [x, y] = projection([lon, lat]) ?? [WIDTH / 2, HEIGHT / 2];
    setCamera({ zoom: 2, x: Math.max(WIDTH / 4, Math.min(WIDTH * 0.75, x)), y: Math.max(HEIGHT / 4, Math.min(HEIGHT * 0.75, y)) });
  };

  return (
    <section className="panel map-panel" aria-labelledby="map-heading">
      <div className="panel-header map-header">
        <div><h2 id="map-heading">Backbone topology</h2><p>{topology.sites.length} sites · {topology.links.length} directed links</p></div>
        <div className="map-selects">
          <label className="sr-only" htmlFor="map-region">Filter by region</label>
          <select id="map-region" value={region} onChange={event => filterRegion(event.target.value)}>
            <option value="all">All regions</option>
            {regions.map(value => <option key={value} value={value}>{value}</option>)}
          </select>
          <label className="sr-only" htmlFor="map-kind">Filter by link type</label>
          <select id="map-kind" value={kind} onChange={event => setKind(event.target.value)}>
            <option value="all">All link types</option>
            {kinds.map(value => <option key={value} value={value}>{title(value)}</option>)}
          </select>
        </div>
      </div>
      {inspectedRun && <div className="map-selects map-case-controls">
        <select aria-label="Failure snapshot" value={selectedFailure} onChange={event => setFailureId(event.target.value)}>
          {inspectedRun.failures.map(item => <option key={item.id} value={item.id}>{item.label}</option>)}
        </select>
        {Boolean(inspectedRun.episodes?.length) && <select aria-label="Demand window" value={episode?.id ?? ''} onChange={event => setEpisodeId(event.target.value)}>
          <option value="">Recurring month</option>{inspectedRun.episodes?.map(item => <option key={item.id} value={item.id}>{item.label}</option>)}
        </select>}
        <select aria-label="Snapshot month" disabled={Boolean(episode)} value={caseOffset} onChange={event => setOffset(Number(event.target.value))}>
          {Array.from({ length: inspectedRun.horizon_months }, (_, index) => <option key={index} value={index}>{monthLabel(inspectedRun.start_month, index)}</option>)}
        </select>
        {snapshot.isPending && <span role="status">Loading snapshot…</span>}
        {snapshot.error && <span role="alert">{snapshot.error.message}</span>}
        {snapshot.data && <span>{gbps(snapshot.data.stranded_gbps)} stranded</span>}
      </div>}
      <div className="map-body">
        <div className="map-toolbar">
          <div className="segment" aria-label="Link utilization view">
            <button type="button" aria-pressed={mode === 'failure'} disabled={!failuresIncluded} onClick={() => setMode('failure')}>Failure peak</button>
            <button type="button" aria-pressed={mode === 'normal'} onClick={() => setMode('normal')}>Normal peak</button>
            {run && <button type="button" aria-pressed={mode === 'case'} onClick={() => setMode('case')}>Case snapshot</button>}
          </div>
          <div className="map-controls" aria-label="Map zoom">
            <button type="button" title="Zoom in" aria-label="Zoom in" disabled={camera.zoom >= 3} onClick={() => setZoom(0.5)}><Plus size={15}/></button>
            <button type="button" title="Zoom out" aria-label="Zoom out" disabled={camera.zoom <= 1} onClick={() => setZoom(-0.5)}><Minus size={15}/></button>
            <button type="button" title="Reset map" aria-label="Reset map" onClick={() => filterRegion('all')}><Maximize size={13}/></button>
          </div>
        </div>
        <svg className="network-map" viewBox={`${startX} ${startY} ${WIDTH / camera.zoom} ${HEIGHT / camera.zoom}`} aria-label="Interactive world map of backbone locations and physical circuits">
          <path className="map-grid" d={grid}/>
          <path className="map-land" d={land}/>
          {[...circuits.entries()].map(([key, linkGroup]) => {
            const link = linkGroup.find(item => item.id === selected) ?? [...linkGroup].sort((a, b) =>
              (utilization(b.id) ?? -1) - (utilization(a.id) ?? -1))[0];
            const from = byId.get(link.source);
            const to = byId.get(link.target);
            if (!from || !to) return null;
            const route: LineString = { type: 'LineString', coordinates: [[from.lon, from.lat], [to.lon, to.lat]] };
            const d = path(route) ?? '';
            const ratio = utilization(link.id);
            const disabled = !link.enabled || (mode === 'case' && snapshot.data?.links[link.id]?.active === false);
            const state = disabled ? 'offline' : ratio == null ? 'no-result' : ratio > threshold ? 'over' : ratio >= threshold * 0.8 ? 'near' : 'normal';
            return (
              <g key={key} role="button" tabIndex={0} aria-label={`${from.id} to ${to.id} ${title(link.kind)} circuit ${key}`} aria-pressed={selected === link.id}
                className={`map-link ${state} ${selected === link.id || hover === link.id ? 'active' : ''} ${link.kind}`}
                onClick={() => selectLink(link.id)} onKeyDown={event => {
                  if (event.key === 'Enter' || event.key === ' ') {
                    event.preventDefault();
                    selectLink(link.id);
                  }
                }} onMouseEnter={() => setHover(link.id)} onMouseLeave={() => setHover(null)}>
                <title>{link.id} · {gbps(link.capacity_gbps)} · {percent(ratio)}</title>
                <path d={d} className="link-halo"/>
                <path d={d} className="link-stroke"/>
                <path d={d} className="link-target"/>
              </g>
            );
          })}
          {topology.sites.map(site => {
            const coordinates = projection([site.lon, site.lat]);
            if (!coordinates) return null;
            const [x, y] = coordinates;
            const [dx, dy] = labels[site.id] ?? [9, -9];
            const isEndpoint = active?.source === site.id || active?.target === site.id;
            const muted = region !== 'all' && region !== site.region;
            return (
              <g className={`map-site ${isEndpoint ? 'endpoint' : ''} ${muted ? 'muted-site' : ''}`} key={site.id} transform={`translate(${x} ${y})`}>
                <title>{site.name} · {site.region}</title>
                <circle className="site-halo" r={isEndpoint ? 8 : 6}/>
                <circle className="site-dot" r={isEndpoint ? 4.5 : 3.5}/>
                {topology.sites.length < 60 && <>
                  <line x2={dx * 0.68} y2={dy * 0.68} vectorEffect="non-scaling-stroke"/>
                  <text x={dx} y={dy} textAnchor={dx > 0 ? 'start' : 'end'} dominantBaseline="central">{site.id}</text>
                </>}
              </g>
            );
          })}
        </svg>
        <div className="map-caption"><Compass size={14}/>{active ? <span>{active.source} → {active.target} · {gbps(active.capacity_gbps)}{activeUtil == null ? '' : ` · ${percent(activeUtil)} ${mode === 'case' ? 'utilization' : 'peak'}`}</span> : <span>Click a circuit to inspect or edit it</span>}</div>
      </div>
      {chosen && caseLink && <div className="snapshot-breakdown" aria-label="Selected direction traffic">
        <strong>{chosen.id} · {run && monthLabel(run.start_month, caseOffset)}</strong>
        {!caseLink.active ? <p>Direction unavailable in this case.</p> : <dl>
          <div><dt>Normal load</dt><dd>{normalLink ? gbps(normalLink.load_gbps) : '—'}</dd></div>
          <div><dt>Net traffic shift</dt><dd>{normalLink ? `${signed(caseLink.load_gbps - normalLink.load_gbps)} Gbps` : '—'}</dd></div>
          <div><dt>Case load</dt><dd>{gbps(caseLink.load_gbps)}</dd></div>
          <div><dt>{headroom < 0 ? 'Over policy limit by' : 'Policy headroom'}</dt><dd>{gbps(Math.abs(headroom))}</dd></div>
        </dl>}
      </div>}
      <div className="map-footer">
        <div className="map-legend" aria-label="Utilization legend">
          <span><i className="legend-key good"/> Within limit</span><span><i className="legend-key warn"/> Near limit</span><span><i className="legend-key bad"/> Above {number(threshold * 100)}%</span>
        </div>
        <div className="map-legend"><span><i className="legend-key dash"/> Subsea</span><span><i className="legend-key disabled"/> Disabled</span></div>
      </div>
      <p className="map-note">Arcs connect circuit endpoints. Their shape illustrates network connectivity rather than the physical cable route.</p>
    </section>
  );
}
