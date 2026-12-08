import { useQuery } from '@tanstack/react-query';
import { date, gbps, number, percent, title } from './format';

interface Operations {
  description: string;
  as_of: string;
  incidents: {
    id: string; group: string; group_kind: string; severity: string; first_seen: string; last_seen: string;
    link_ids: string[]; peak_utilization: number; peak_policy_excess_gbps: number; correlated_probe_ids: string[]; reason: string;
  }[];
  suppressed: { group: string; link_ids: string[]; start: string; end: string; reason: string }[];
  probes: { id: string; service: string; source: string; target: string; route_link_ids: string[]; peak_change: number }[];
  signals: {
    failure_exposure: { link_id: string; failure_group: string; utilization: number; stranded_gbps: number; limit: number };
    runway: { link_id: string; exhaustion_month: string | null; order_by: string | null; within_90_days: boolean; assumption: string };
    stale: { link_id: string; last_seen: string; age_minutes: number }[];
  };
}

async function loadOperations() {
  const response = await fetch('/api/evidence/operations');
  if (!response.ok) throw new Error(`Operations evidence returned HTTP ${response.status}.`);
  return response.json() as Promise<Operations>;
}

function utcTime(value: string) {
  return new Date(value).toLocaleTimeString('en-GB', { timeZone: 'UTC', hour: '2-digit', minute: '2-digit' });
}

export function OperationsIncident() {
  const data = useQuery({ queryKey: ['route-aware-operations'], queryFn: loadOperations });
  const report = data.data;
  const incident = report?.incidents[0];
  const signals = report?.signals;
  return <section className="panel" aria-labelledby="operations-heading">
    <div className="panel-header"><div><h2 id="operations-heading">Route-aware incident</h2><p>{report?.description ?? 'A route-based exercise on the demo topology.'}</p></div>{report && <span className="badge">Generated probe samples</span>}</div>
    {data.error ? <p className="error" role="alert">{data.error.message}</p> : !report ? <p className="empty-state" role="status">Loading incident evidence…</p> : <>
      {incident && <div className="guide-evidence-body"><p><strong>{incident.group}</strong> {title(incident.group_kind)} · {title(incident.severity)} severity · {utcTime(incident.first_seen)}–{utcTime(incident.last_seen)} UTC</p>
        <p><strong>Impact</strong> {percent(incident.peak_utilization)} peak utilization · {gbps(incident.peak_policy_excess_gbps)} above planning limit · {incident.link_ids.join(', ')}.</p>
        <p>{incident.reason}</p></div>}
      <div className="table-wrap"><table>
        <thead><tr><th>Service probe</th><th>Modeled link path</th><th className="num">P95 change</th><th>Incident association</th></tr></thead>
        <tbody>{report.probes.map(probe => <tr key={probe.id}><td><strong>{probe.source} → {probe.target}</strong><small className="table-secondary">{title(probe.service)}</small></td><td><code>{probe.route_link_ids.join(' → ')}</code></td><td className="num">{probe.peak_change > 0 ? '+' : ''}{percent(probe.peak_change)}</td><td>{incident?.correlated_probe_ids.includes(probe.id) ? 'Path and time overlap' : 'Off the incident path'}</td></tr>)}</tbody>
      </table></div>
      {signals && <div className="guide-evidence-body operations-signals">
        {report.suppressed.map(item => <p key={`${item.group}-${item.start}`}><strong>Maintenance</strong> {item.group} suppressed {number(item.link_ids.length)} link alerts from {utcTime(item.start)} to {utcTime(item.end)} UTC.</p>)}
        <p><strong>Failure exposure</strong> {signals.failure_exposure.link_id} reaches {percent(signals.failure_exposure.utilization)} against a {percent(signals.failure_exposure.limit)} limit when {signals.failure_exposure.failure_group} is removed.</p>
        <p><strong>Capacity runway</strong> {signals.runway.link_id} reaches its limit in {date(signals.runway.exhaustion_month)}. Order by {date(signals.runway.order_by)}. <span title={signals.runway.assumption}>{signals.runway.within_90_days ? 'Within 90 days of the exercise date.' : 'Outside the 90-day planning window.'}</span></p>
        {signals.stale.map(item => <p key={item.link_id}><strong>Stale counters</strong> {item.link_id} last sampled {number(item.age_minutes)} minutes before {utcTime(report.as_of)} UTC.</p>)}
      </div>}
    </>}
  </section>;
}
