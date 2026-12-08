import { useQuery } from '@tanstack/react-query';
import { ArrowUpRight, Database, Link2, Route, Target } from 'lucide-react';
import { ErrorMessage, Loading } from './Analytics';
import { gbps, number, percent } from './format';

interface PublicReplay {
  source: string;
  mode: 'routing-reconstruction' | 'independent-counters';
  independent_link_measurements: boolean;
  summary: string;
  provenance: { label: string; url: string; role: string }[];
  sample: { start: string; end: string; interval_minutes: number; intervals: number; sites: number; directed_links: number; traffic_gbps: number; archive_intervals?: number; clock_basis?: string };
  metrics: { median_absolute_error_gbps: number; median_relative_error: number | null; wape: number | null; total_stranded_gbps: number; matched_routes?: number; compared_routes?: number };
  modeled_outage?: ModeledOutage;
  rows: { link_id: string; source: string; target: string; modeled_gbps: number; reference_gbps: number; relative_error: number | null }[];
}

interface OutageLink { link_id: string; source: string; target: string; baseline_gbps: number; outage_gbps: number; delta_gbps: number; }
interface ModeledOutage {
  label: string;
  description: string;
  failed_directions: OutageLink[];
  shifted_links: OutageLink[];
  example: { source: string; target: string; demand_gbps: number; before_links: string[]; after_links: string[] };
  stranded_gbps: number;
  changed_routes: number;
  compared_routes: number;
}
interface TcpReplay {
  scope: string;
  cases: {
    case: string; sent_bytes: number; received_bytes: Record<string, number>;
    uniform: { median_absolute_pct_error: number };
    static_pin: { median_absolute_pct_error: number };
    explicit_failover: { median_absolute_pct_error: number };
  }[];
}

async function loadEvidence<T>(name: string): Promise<T> {
  const response = await fetch(`/api/evidence/${name}`);
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(typeof data.detail === 'string' ? data.detail : `Evidence unavailable (HTTP ${response.status}).`);
  }
  return response.json() as Promise<T>;
}

function replayTime(value: string) {
  const utc = value.replace(/(Z|\+00:00)$/, '').replace('T', ' ');
  return `${utc} UTC`;
}

function replayGbps(value: number) {
  return `${new Intl.NumberFormat('en-US', { maximumFractionDigits: 5 }).format(value)} Gbps`;
}

function OutageEvidence({ outage }: { outage: ModeledOutage }) {
  function route(links: string[]) { return links.length ? links.join(' · ') : 'Unreachable'; }
  return <section className="panel">
    <div className="panel-header"><div><h2>Modeled outage on archived demand</h2><p>{outage.label} · {outage.description}</p></div></div>
    <div className="guide-evidence-body"><p><strong>Impact</strong> {number(outage.changed_routes)} of {number(outage.compared_routes)} paths change. {replayGbps(outage.stranded_gbps)} is stranded. Both directions of the chosen circuit are disabled while archived demand stays fixed.</p>
      {outage.example && <><p><strong>Example</strong> {outage.example.source} → {outage.example.target} carries {replayGbps(outage.example.demand_gbps)}.</p><p><strong>Before</strong> {route(outage.example.before_links)}</p><p><strong>After</strong> {route(outage.example.after_links)}</p></>}
    </div>
    <div className="table-wrap"><table><thead><tr><th>Directed link</th><th>Effect</th><th className="num">Original</th><th className="num">After modeled outage</th><th className="num">Change</th></tr></thead><tbody>{[...outage.failed_directions.map(link => ({link, kind: 'Removed'})), ...outage.shifted_links.map(link => ({link, kind: 'Load shifted'}))].map(({ link, kind }) => <tr key={link.link_id}><td><strong>{link.source} → {link.target}</strong></td><td>{kind}</td><td className="num">{replayGbps(link.baseline_gbps)}</td><td className="num">{replayGbps(link.outage_gbps)}</td><td className="num">{link.delta_gbps > 0 ? '+' : ''}{replayGbps(link.delta_gbps)}</td></tr>)}</tbody></table></div>
  </section>;
}

function TcpEvidence() {
  const data = useQuery({ queryKey: ['public-evidence', 'tcp'], queryFn: () => loadEvidence<TcpReplay>('tcp-replay') });
  const report = data.data;
  if (!report) return data.error ? <ErrorMessage error={data.error}/> : <Loading text="Loading loopback receiver counts…"/>;
  const label = (value: string) => ({ setup: 'Calibration flows', holdout: 'Held-out flows', cut: 'Path A disabled' })[value] ?? value;
  return <section className="panel">
    <div className="panel-header"><div><h2>TCP payload counts on one machine</h2><p>{report.scope}</p></div></div>
    <div className="guide-evidence-body"><p>Two relay paths use TCP sockets on the same host. The table compares predicted payload bytes with counts at the receiving sockets. The held-out batch changes the flow mix. The last row disables path A and sends all payload through B. Measuring WAN throughput or packet loss would require a separate experiment.</p></div>
    <div className="table-wrap"><table><thead><tr><th>Experiment</th><th className="num">Bytes sent</th><th className="num">Path A received</th><th className="num">Path B received</th><th className="num">Uniform split error</th><th className="num">Static pin error</th><th className="num">Explicit failover error</th></tr></thead><tbody>{report.cases.map(item => <tr key={item.case}><td><strong>{label(item.case)}</strong></td><td className="num">{number(item.sent_bytes)}</td><td className="num">{number(item.received_bytes.AT)}</td><td className="num">{number(item.received_bytes.BT)}</td><td className="num">{number(item.uniform.median_absolute_pct_error)}%</td><td className="num">{number(item.static_pin.median_absolute_pct_error)}%</td><td className="num">{number(item.explicit_failover.median_absolute_pct_error)}%</td></tr>)}</tbody></table></div>
  </section>;
}

export function Evidence() {
  const evidence = useQuery({ queryKey: ['public-evidence', 'replay'], queryFn: () => loadEvidence<PublicReplay>('public-replay') });
  const report = evidence.data;
  return <>
    <div className="page-heading"><div><h1>Public data evidence</h1><p>Reproduce how the routing engine assigns archival backbone traffic to links.</p></div>{report && <span className="badge"><Database size={14}/> {report.independent_link_measurements ? 'Independent counter replay' : 'Archive-derived reference'}</span>}</div>
    {evidence.isError ? <ErrorMessage error={evidence.error}/> : !report ? <Loading text="Loading the archival replay…"/> : <>
      <section className="panel evidence-intro"><div className="panel-header"><div><h2>{report.independent_link_measurements ? 'Independent counter replay' : 'Archive reconstruction check'}</h2><p>{report.summary}</p></div></div>
        <div className="guide-evidence-body"><p><strong>Evidence boundary</strong> {report.independent_link_measurements ? 'Link observations come from independent traffic measurements.' : 'The planner derives paths from published OSPF weights. The reference uses the published routing matrix. Both receive the same archived origin–destination demand, so matching rates check routing consistency. Operational load accuracy requires separately collected interface counters.'}</p>
          <p><strong>Sample</strong> {replayTime(report.sample.start)} to {replayTime(report.sample.end)} · {report.sample.intervals} synchronized {report.sample.interval_minutes}-minute {report.sample.intervals === 1 ? 'sample' : 'samples'} · {report.sample.sites} sites · {report.sample.directed_links} directed links{report.sample.archive_intervals ? ` · ${number(report.sample.archive_intervals)} archive intervals reviewed` : ''}</p>
          {report.sample.clock_basis && <p><strong>Clock basis</strong> {report.sample.clock_basis}</p>}</div>
      </section>
      <div className="metrics-grid three">
        <div className="panel metric"><span className="metric-icon teal"><Route size={17}/></span><div><div className="metric-label">{report.metrics.compared_routes == null ? 'Sample demand' : 'Archived routes matched'}</div><div className="metric-value">{report.metrics.compared_routes == null ? gbps(report.sample.traffic_gbps) : `${report.metrics.matched_routes ?? 0} / ${report.metrics.compared_routes}`}</div></div></div>
        <div className="panel metric"><span className="metric-icon teal"><Target size={17}/></span><div><div className="metric-label">{report.independent_link_measurements ? 'WAPE against interface counters' : 'Demand in the selected hour'}</div><div className="metric-value">{report.independent_link_measurements ? percent(report.metrics.wape) : replayGbps(report.sample.traffic_gbps)}</div></div></div>
        <div className="panel metric"><span className="metric-icon teal"><Link2 size={17}/></span><div><div className="metric-label">Stranded demand</div><div className="metric-value">{replayGbps(report.metrics.total_stranded_gbps)}</div></div></div>
      </div>
      <section className="panel"><div className="panel-header"><div><h2>Directed link reconstruction</h2><p>{report.independent_link_measurements ? 'Difference from independent counters' : 'Difference between the two routing calculations'} · median absolute difference {replayGbps(report.metrics.median_absolute_error_gbps)}</p></div></div>
        <div className="table-wrap"><table><thead><tr><th>Directed link</th><th className="num">Modeled load</th><th className="num">{report.independent_link_measurements ? 'Measured load' : 'Archive-derived reference'}</th><th className="num">Relative difference</th></tr></thead><tbody>{report.rows.map(row => <tr key={row.link_id}><td><strong>{row.source} → {row.target}</strong><small className="table-secondary">{row.link_id}</small></td><td className="num">{replayGbps(row.modeled_gbps)}</td><td className="num">{replayGbps(row.reference_gbps)}</td><td className="num">{percent(row.relative_error)}</td></tr>)}</tbody></table></div>
      </section>
      {report.modeled_outage && <OutageEvidence outage={report.modeled_outage}/>}
      <TcpEvidence/>
      <section className="panel"><div className="panel-header"><div><h2>Source provenance</h2><p>{report.source}</p></div></div><ul className="evidence-sources">{report.provenance.map(record => <li key={record.url}><a href={record.url} target="_blank" rel="noreferrer" className="link-cell">{record.label} <ArrowUpRight size={14}/></a><p>{record.role}</p></li>)}</ul></section>
    </>}
  </>;
}
