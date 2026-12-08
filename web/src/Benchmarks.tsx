import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import type { Topology } from './api';
import { number } from './format';

interface BenchmarkRun {
  sites: number;
  directed_links: number;
  demand_pairs: number;
  failure_cases: number;
  snapshots: number;
  workers: number;
  cached_speedup: number;
  fresh_full_sweep_seconds: number;
  reused_full_sweep_seconds: number;
  failure_sweep_speedup: number;
}

interface BenchmarkBatch {
  cpu: string;
  python: string;
  failure_scope: string;
  runs: BenchmarkRun[];
}

interface BenchmarkReport extends BenchmarkBatch {
  dense_demand?: BenchmarkBatch;
}

async function load<T>(path: string): Promise<T> {
  const response = await fetch(`/api/${path}`);
  if (!response.ok) throw new Error(`The planner returned HTTP ${response.status}.`);
  return response.json() as Promise<T>;
}

const regions = [
  { id: 'US', name: 'United States', color: '#69d3b4' },
  { id: 'EU', name: 'Europe', color: '#86a8f6' },
  { id: 'APAC', name: 'Asia Pacific', color: '#f1b879' },
] as const;

function ScaleTopology({ topology }: { topology: Topology }) {
  const drawing = useMemo(() => {
    const points = new Map<string, [number, number]>();
    const groups = regions.map(({ id, color, name }, index) => {
      const sites = topology.sites.filter(site => site.region === id);
      const west = Math.min(...sites.map(site => site.lon));
      const east = Math.max(...sites.map(site => site.lon));
      const south = Math.min(...sites.map(site => site.lat));
      const north = Math.max(...sites.map(site => site.lat));
      const left = 26 + 300 * index;
      const markers = sites.map(site => {
        const x = left + 21 + (site.lon - west) / Math.max(east - west, 1) * 216;
        const y = 71 + (north - site.lat) / Math.max(north - south, 1) * 133;
        points.set(site.id, [x, y]);
        return `M${x.toFixed(1)} ${y.toFixed(1)}h0.1`;
      }).join('');
      return { id, name, left, color, count: sites.length, markers };
    });
    const physical = new Set<string>();
    const links = topology.links.map(link => {
      const id = link.physical_id ?? link.id;
      if (physical.has(id)) return '';
      physical.add(id);
      const source = points.get(link.source);
      const target = points.get(link.target);
      if (!source || !target) return '';
      return `M${source.map(value => value.toFixed(1)).join(' ')}L${target.map(value => value.toFixed(1)).join(' ')}`;
    }).join('');
    return { groups, links };
  }, [topology]);
  return <svg role="img" aria-label={`Schematic of ${topology.sites.length} sites and ${topology.links.length} directed links across three regions`}
    viewBox="0 0 900 244" style={{ width: '100%', display: 'block', background: '#10201e' }}>
    {drawing.groups.map(group => <g key={group.id}>
      <rect x={group.left} y="22" width="258" height="200" rx="10" fill="#132825" stroke="#32524a"/>
      <text x={group.left + 17} y="51" fill="#c4e0d6" fontSize="13">{group.name} · {group.count}</text>
    </g>)}
    <path d={drawing.links} fill="none" stroke="#718f87" strokeWidth="0.65" opacity="0.35"/>
    {drawing.groups.map(group => <path key={group.id} d={group.markers} fill="none" stroke={group.color}
      strokeWidth={topology.sites.length > 250 ? '2.5' : '4'} strokeLinecap="round"/>)}
  </svg>;
}

export function Benchmarks() {
  const [size, setSize] = useState(1000);
  const report = useQuery({ queryKey: ['benchmarks'], queryFn: () => load<BenchmarkReport>('benchmarks') });
  const topology = useQuery({ queryKey: ['scale-topology', size], queryFn: () => load<Topology>(`topologies/scale-${size}`) });
  const times = new Intl.NumberFormat('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 3 });

  const batches = report.data ? [report.data, ...(report.data.dense_demand ? [report.data.dense_demand] : [])] : [];

  return <>
    <div className="page-heading"><div><h1>Benchmarks</h1>
      <p>Measured routing runs on seeded three-region backbones.</p></div></div>
    <section className="panel">
      <div className="panel-header"><div><h2>Physical circuit and fiber-group sweep</h2>
        <p>The sparse and dense workloads were measured separately. Compare fresh and reused routes within the same row.</p></div></div>
      {report.isPending && <p role="status">Loading the benchmark report…</p>}
      {report.error && <p role="alert">{report.error.message}</p>}
      {report.data && <div className="table-wrap"><table>
        <thead><tr><th>Host CPU</th><th>Sites</th><th>Directed links</th><th>Failure cases</th><th>OD pairs</th><th>Fresh plans</th><th>Reuse routes</th><th>Sweep speedup</th><th>Snapshot speedup</th></tr></thead>
        <tbody>{batches.flatMap(batch => batch.runs.map(run => <tr key={`${run.sites}-${run.demand_pairs}`}>
          <td>{batch.cpu}</td>
          <td>{number(run.sites)}</td><td>{number(run.directed_links)}</td><td>{number(run.failure_cases)}</td><td>{number(run.demand_pairs)}</td>
          <td>{times.format(run.fresh_full_sweep_seconds)} s</td><td>{times.format(run.reused_full_sweep_seconds)} s</td>
          <td>{number(run.failure_sweep_speedup)}×</td><td>{number(run.cached_speedup)}×</td>
        </tr>))}</tbody>
      </table></div>}
      {report.data && <div className="panel-header"><p>Sweeps use one demand timestamp and {report.data.runs[0]?.workers} workers. Snapshot speedup compares {report.data.runs[0]?.snapshots} timestamps on the same graph.</p></div>}
    </section>
    <section className="panel">
      <div className="panel-header"><div><h2>Generated topology</h2><p>Three regions with terrestrial mesh paths and diverse subsea cables.</p></div>
        <label className="field"><span>Site count</span><select value={size} onChange={event => setSize(Number(event.target.value))}>
          <option value="50">50 sites</option><option value="250">250 sites</option><option value="1000">1,000 sites</option>
        </select></label>
      </div>
      {topology.isPending && <p role="status">Loading the topology…</p>}
      {topology.error && <p role="alert">{topology.error.message}</p>}
      {topology.data && <ScaleTopology topology={topology.data}/>}
    </section>
  </>;
}
