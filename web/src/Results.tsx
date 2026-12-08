import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ArrowDownToLine, ArrowRight, CalendarClock, CircleAlert, FileText, GitCompareArrows, Info, RadioTower, Route, Unplug } from 'lucide-react';
import type { CapacityPlan, Configuration, Diff, Link, Run } from './api';
import { api } from './api';
import { date, gbps, number, percent, signed } from './format';
import { downloadCsv, QuarterlyReport } from './QuarterlyReport';
import { LaunchReport } from './LaunchReport';

export function RunMetrics({ run, diff }: { run?: Run; diff?: Diff }) {
  const summary = run?.summary;
  const entries = [
    { icon: RadioTower, label: 'Overloaded links', value: summary && number(summary.overloaded_links), delta: diff?.summary.overloaded_links, unit: '', tone: 'red' },
    { icon: Unplug, label: 'Stranded demand', value: summary && number(summary.stranded_gbps), delta: diff?.summary.stranded_gbps, unit: 'Gbps', tone: 'orange' },
    { icon: Route, label: 'Directional additions', value: summary && number(summary.total_upgrade_gbps), delta: diff?.summary.total_upgrade_gbps, unit: 'Gbps', tone: 'teal' },
    { icon: GitCompareArrows, label: run?.failure_equivalence ? 'Distinct outages' : 'Named failures', value: summary && number(run?.failure_equivalence?.distinct_count ?? summary.failure_count), delta: undefined, unit: run?.failure_equivalence && summary ? `/ ${summary.failure_count} named` : '', tone: 'blue' },
  ];
  return <div className="metrics-grid">{entries.map(({ icon: Icon, label, value, delta, unit, tone }) => (
    <div className="panel metric" key={label}>
      <span className={`metric-icon ${tone}`}><Icon size={17} strokeWidth={1.8}/></span>
      <div><div className="metric-label">{label}</div><div className="metric-value">{value ?? '—'} {unit && <small>{unit}</small>}</div></div>
      {delta !== undefined && <span className={`metric-delta ${delta > 0 ? 'regression' : delta < 0 ? 'improvement' : ''}`} title="Change from baseline">{signed(delta)}</span>}
    </div>
  ))}</div>;
}

export function CapacityTable({ rows, links, selectLink, onlyUpdates = false, limit }: {
  rows: CapacityPlan[];
  links: Link[];
  selectLink?: (id: string) => void;
  onlyUpdates?: boolean;
  limit?: number;
}) {
  const byId = useMemo(() => new Map(links.map(link => [link.id, link])), [links]);
  const items = rows.filter(row => !onlyUpdates || row.add_gbps > 0).toSorted((left, right) =>
    (left.order_by ?? '9999').localeCompare(right.order_by ?? '9999') || right.traffic_at_risk_gbps - left.traffic_at_risk_gbps || left.link_id.localeCompare(right.link_id));
  if (!items.length) return <p className="empty-state">No links in this view require an upgrade.</p>;
  return <div className="table-wrap"><table>
    <thead><tr><th>Directed link</th><th className="num">Capacity</th><th className="num">Worst peak</th><th>Driving case</th><th>Exhaustion</th><th>Order by</th><th className="num">Add</th></tr></thead>
    <tbody>{items.slice(0, limit).map(row => {
      const link = byId.get(row.link_id);
      return <tr key={row.link_id}>
        <td>
          {selectLink ? <button type="button" className="link-cell" onClick={() => selectLink(row.link_id)}>{link ? <>{link.source}<ArrowRight size={13}/>{link.target}</> : row.link_id}</button>
            : <span className="directed-label">{link ? `${link.source} → ${link.target}` : row.link_id}</span>}
          {link && <small className="table-secondary">{row.link_id}</small>}
        </td>
        <td className="num">{gbps(row.capacity_gbps)}</td>
        <td className="num"><span className={`util-pill ${row.add_gbps > 0 ? 'hot' : ''}`}>{percent(row.peak_utilization)}</span></td>
        <td><code>{row.driving_failure_id ?? '—'}</code>{row.driving_service && <small className="table-secondary">{row.driving_service}</small>}</td>
        <td>{date(row.exhaustion_month)}</td><td>{date(row.order_by)}</td>
        <td className="num">{row.add_gbps > 0 ? <strong className="upgrade">+{gbps(row.add_gbps)}</strong> : '—'}</td>
      </tr>;
    })}</tbody>
  </table></div>;
}

function exportCsv(rows: CapacityPlan[]) {
  const columns: (keyof CapacityPlan)[] = ['link_id', 'capacity_gbps', 'peak_utilization', 'required_gbps', 'add_gbps', 'driving_failure_id', 'driving_service', 'exhaustion_month', 'order_by', 'traffic_at_risk_gbps'];
  downloadCsv('backbone-capacity-plan.csv', columns, rows.map(row => columns.map(column => row[column])));
}

export function Results({ run, diff, links, selectLink, scenario, onEdit, config, scenarioName, unavailableComparison }: { run?: Run; diff?: Diff; links: Link[]; selectLink: (id: string) => void; scenario: boolean; onEdit: () => void; config?: Configuration; scenarioName?: string; unavailableComparison?: string }) {
  const [view, setTab] = useState<'upgrades' | 'timeline' | 'diff' | 'pairs' | 'quarterly' | 'launch'>('upgrades');
  const tab = view === 'launch' && !run?.episodes?.length ? 'upgrades' : view;
  const [onlyUpdates, setOnlyUpdates] = useState(true);
  const [nearTerm, setNearTerm] = useState(false);
  const [showInfo, setShowInfo] = useState(false);
  const [showMemo, setShowMemo] = useState(false);
  const memo = useQuery({ queryKey: ['run-memo', run?.id], queryFn: () => api.runMemo(run!.id), enabled: Boolean(run && showMemo) });
  const linkById = useMemo(() => new Map(links.map(link => [link.id, link])), [links]);
  if (!run) return <section className="panel empty-state">Planning results will appear when the baseline run is ready.</section>;
  const plans = run.links.filter(row => !onlyUpdates || row.add_gbps > 0);
  const worstPairs = run.pairs.filter(pair => pair.stranded_gbps > 0 || (pair.latency_stretch ?? 0) > 1)
    .toSorted((a, b) => b.stranded_gbps - a.stranded_gbps || (b.latency_stretch ?? 0) - (a.latency_stretch ?? 0)).slice(0, 25);
  const endWindow = new Date(`${run.start_month}-01T00:00:00Z`);
  endWindow.setUTCMonth(endWindow.getUTCMonth() + 6);
  const timeline = run.links.filter(row => row.add_gbps > 0 && row.order_by && (!nearTerm || new Date(row.order_by) < endWindow));
  const grouped = new Map<string, CapacityPlan[]>();
  timeline.toSorted((a, b) => (a.order_by ?? '').localeCompare(b.order_by ?? '')).forEach(row => {
    const [year, month] = row.order_by!.split('-');
    const quarter = `Q${Math.ceil(Number(month) / 3)} ${year}`;
    grouped.set(quarter, [...(grouped.get(quarter) ?? []), row]);
  });
  const tabs = [
    { id: 'upgrades', label: 'Upgrade plan' }, { id: 'timeline', label: 'Order timeline' },
    { id: 'diff', label: 'Baseline diff' }, { id: 'pairs', label: 'Demand impact' }, { id: 'quarterly', label: 'Quarterly report' }, { id: 'launch', label: 'Launch episodes' },
  ] as const;

  return <section className="panel results-panel" aria-labelledby="results-heading">
    <div className="panel-header">
      <div><h2 id="results-heading">Capacity results</h2><p>{scenario ? 'Scenario run' : 'Baseline'} · {date(run.start_month)} start · {run.horizon_months} months</p></div>
      <div className="row-actions">
        <button className="button secondary compact" type="button" onClick={() => setShowMemo(!showMemo)} aria-expanded={showMemo}><FileText size={15}/> Planning memo</button>
        <button className="button secondary compact" type="button" onClick={() => setShowInfo(!showInfo)} aria-expanded={showInfo}><Info size={15}/> Run details</button>
        <button className="button secondary compact" type="button" onClick={() => exportCsv(plans)} disabled={!plans.length}><ArrowDownToLine size={15}/> CSV</button>
      </div>
    </div>
    {showMemo && <div className="guide-evidence-body planning-memo" aria-live="polite">
      {memo.error ? <p role="alert">{memo.error.message}</p> : memo.data ? <><p><strong>Summary from saved calculation results</strong></p><pre>{memo.data.text}</pre></> : <p>Loading the planning memo…</p>}
    </div>}
    {run.demand_forecast && <div className="guide-evidence-body forecast-provenance"><p><strong>{run.demand_forecast.percentile} fitted sizing</strong> {run.demand_forecast.model} · {run.demand_forecast.grouping} · {run.demand_forecast.source} through {date(run.demand_forecast.archive_through)}.</p><p>{run.demand_forecast.assumption}</p>{run.demand_forecast.fallback_groups.length > 0 && <p>Configured rates applied to {number(run.demand_forecast.fallback_groups.length)} sparse forecast groups.</p>}</div>}
    {showInfo && <dl className="provenance"><div><dt>Scenario</dt><dd><code>{run.scenario_id}</code></dd></div>{Object.entries(run.provenance).map(([key, value]) => <div key={key}><dt>{key.replaceAll('_', ' ')}</dt><dd><code>{value}</code></dd></div>)}</dl>}
    <div className="tabs" aria-label="Capacity results views">{tabs.filter(item => item.id !== 'launch' || run.episodes?.length).map(item => <button key={item.id} type="button" aria-pressed={tab === item.id} onClick={() => setTab(item.id)}>{item.label}</button>)}</div>
    {tab === 'quarterly' && <QuarterlyReport run={run} config={config} scenarioName={scenarioName}/>}
    {tab === 'launch' && <LaunchReport run={run} selectLink={selectLink}/>}
    {tab === 'upgrades' && <><div className="table-options"><label className="checkbox-label"><input type="checkbox" checked={onlyUpdates} onChange={event => setOnlyUpdates(event.target.checked)}/> Links requiring upgrades</label><span>{plans.length} links</span></div><CapacityTable rows={run.links} links={links} selectLink={selectLink} onlyUpdates={onlyUpdates}/></>}
    {tab === 'timeline' && <>
      <div className="table-options"><label className="checkbox-label"><input type="checkbox" checked={nearTerm} onChange={event => setNearTerm(event.target.checked)}/> Orders due through the first six months</label><CalendarClock size={16}/></div>
      {!grouped.size && <p className="empty-state">No upgrade orders are due in this window.</p>}
      <div className="quarter-list">{[...grouped].map(([quarter, rows]) => <div className="quarter" key={quarter}>
        <div><h3>{quarter}</h3><p>{rows.length} links · {gbps(rows.reduce((total, row) => total + row.add_gbps, 0))}</p></div>
        <ul>{rows.map(row => <li key={row.link_id}><button className="link-cell" type="button" onClick={() => selectLink(row.link_id)}>{row.link_id}</button><span>{date(row.order_by)}</span><strong>+{gbps(row.add_gbps)}</strong></li>)}</ul>
      </div>)}</div>
    </>}
    {tab === 'diff' && (!scenario ? <div className="empty-state"><GitCompareArrows size={21}/><p>Run a scenario to compare it with the unedited network.</p><button className="button secondary compact" type="button" onClick={onEdit}>Go to scenario controls</button></div> : !diff ? <p className="empty-state">{unavailableComparison ?? "Loading the baseline comparison…"}</p> : !diff.links.length ? <p className="empty-state">The capacity plan matches the baseline.</p> : <div className="table-wrap"><table><thead><tr><th>Directed link</th><th className="num">Capacity change</th><th className="num">Peak change</th><th className="num">Upgrade change</th><th className="num">Risk change</th><th className="num">Order-by shift</th><th>Driving case</th></tr></thead><tbody>{diff.links.map(row => {
      const link = linkById.get(row.link_id);
      return <tr key={row.link_id}><td><button className="link-cell" type="button" onClick={() => selectLink(row.link_id)}>{link ? `${link.source} → ${link.target}` : row.link_id}</button>{link && <small className="table-secondary">{row.link_id}</small>}</td><td className="num">{signed(row.capacity_gbps ?? 0)} Gbps</td><td className="num">{signed(row.peak_utilization ?? 0, 100)} pp</td><td className="num">{signed(row.add_gbps ?? 0)} Gbps</td><td className="num">{row.traffic_at_risk_gbps == null ? '—' : `${signed(row.traffic_at_risk_gbps)} Gbps`}</td><td className="num">{row.order_by_month_delta == null ? '—' : `${signed(row.order_by_month_delta)} mo`}</td><td><code>{row.driving_failure_id ?? '—'}</code></td></tr>;
    })}</tbody></table></div>)}
    {tab === 'pairs' && (worstPairs.length ? <div className="table-wrap"><table><thead><tr><th>Site pair</th><th>Service</th><th className="num">Stranded</th><th className="num">Normal path</th><th className="num">Failure path</th><th>Failure</th></tr></thead><tbody>{worstPairs.map(pair => <tr key={`${pair.source}-${pair.target}-${pair.service}-${pair.failure_id}`}><td><strong>{pair.source} → {pair.target}</strong></td><td>{pair.service}</td><td className="num">{gbps(pair.stranded_gbps)}</td><td className="num">{pair.normal_latency_ms == null ? '—' : `${number(pair.normal_latency_ms)} ms`}</td><td className="num">{pair.latency_ms == null ? 'Unreachable' : `${number(pair.latency_ms)} ms`}</td><td><code>{pair.failure_id}</code></td></tr>)}</tbody></table></div> : <div className="empty-state"><CircleAlert size={20}/><p>No pairs lost reachability or saw longer paths.</p></div>)}
  </section>;
}
