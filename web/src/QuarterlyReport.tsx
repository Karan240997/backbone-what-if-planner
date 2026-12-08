import { ArrowDownToLine, Printer } from 'lucide-react';
import type { CapacityPlan, Configuration, Run } from './api';
import { date, gbps, number, percent, title } from './format';

interface Quarter {
  label: string;
  start: string;
  upgrades: CapacityPlan[];
  capacity: number;
}

export function downloadCsv(filename: string, headings: string[], rows: unknown[][]) {
  // Spreadsheet programs can evaluate text cells that begin with formula characters. Keep link labels as text.
  const sanitize = (value: unknown) => {
    const raw = String(value ?? '');
    const safe = typeof value !== 'number' && /^[=+\-@\t\r]/.test(raw) ? `'${raw}` : raw;
    return `"${safe.replaceAll('"', '""')}"`;
  };
  const text = [headings, ...rows].map(row => row.map(sanitize).join(',')).join('\r\n');
  const objectUrl = URL.createObjectURL(new Blob([text], { type: 'text/csv;charset=utf-8;' }));
  const link = document.createElement('a');
  link.href = objectUrl;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
}

function quarters(links: CapacityPlan[]): Quarter[] {
  const grouped = new Map<string, Quarter>();
  for (const link of links) {
    if (link.add_gbps <= 0) continue;
    // Lead time can move an order into an earlier quarter than the first limit breach.
    const [year, month] = (link.order_by ?? '').split('-');
    const quarter = Math.ceil(Number(month) / 3);
    const firstMonth = quarter ? `${year}-${String((quarter - 1) * 3 + 1).padStart(2, '0')}` : '9999';
    const row = grouped.get(firstMonth) ?? { label: quarter ? `Q${quarter} ${year}` : 'Unscheduled', start: firstMonth, upgrades: [], capacity: 0 };
    row.upgrades.push(link);
    row.capacity += link.add_gbps;
    grouped.set(firstMonth, row);
  }
  return [...grouped.values()].sort((a, b) => a.start.localeCompare(b.start)).map(row => ({ ...row, upgrades: row.upgrades.toSorted((a, b) => (a.order_by ?? '').localeCompare(b.order_by ?? '') || a.link_id.localeCompare(b.link_id)) }));
}

export function QuarterlyReport({ run, config, scenarioName }: { run: Run; config?: Configuration; scenarioName?: string }) {
  const rows = quarters(run.links);
  const policy = config?.policy;
  const failureLabels = run.failure_sets.map(id => config?.failure_sets.find(item => item.id === id)?.label ?? id);
  const caseLabel = config?.growth_cases.find(item => item.id === run.growth_case)?.label ?? title(run.growth_case);
  const overrides = Object.entries(run.inputs?.service_growth ?? run.service_growth ?? {});
  function exportReport() {
    const allRows = rows.map(quarter => [quarter.label, quarter.start === '9999' ? '' : quarter.start, quarter.upgrades.length, quarter.capacity, quarter.upgrades[0]?.order_by, run.id]);
    downloadCsv('backbone-quarterly-plan.csv', ['quarter', 'quarter_start', 'directed_links', 'recommended_add_gbps', 'first_order_by', 'run_id'], allRows);
  }
  return <section className="quarter-report printable" aria-labelledby="quarterly-report-heading">
    <div className="panel-header"><div><h3 id="quarterly-report-heading">Quarterly capacity plan</h3><p>{scenarioName ?? 'Baseline topology'} · Orders grouped by lead-time-adjusted order date</p></div><div className="row-actions print-actions">
      <button type="button" className="button secondary compact" onClick={exportReport}><ArrowDownToLine size={15}/> Quarterly CSV</button>
      <button type="button" className="button secondary compact" onClick={() => window.print()}><Printer size={15}/> Print / save PDF</button>
    </div></div>
    <div className="quarter-assumptions">
      <p><strong>Assumptions</strong> {caseLabel} · {date(run.start_month)} start · {run.horizon_months} months.</p>
      {run.demand_forecast && <p>Fitted {run.demand_forecast.percentile} demand from {run.demand_forecast.source}. {run.demand_forecast.assumption}</p>}
      {overrides.length > 0 && <p>Annual service overrides: {overrides.map(([service, rate]) => `${title(service)} ${percent(rate)}`).join(", ")}.</p>}
      <p>Failure sets: {failureLabels.length ? failureLabels.join(', ') : 'Normal routing only'}.{policy && ` Planning limits are ${percent(policy.util_limit.normal)} in normal operations and ${percent(policy.util_limit.failure)} under failure.`}</p>
      <p><strong>Decision</strong> {rows.length ? `Schedule ${gbps(run.summary.total_upgrade_gbps)} of recommended capacity across ${number(run.summary.recommended_links)} directed links. Use the full ISO order date when coordinating individual upgrades.` : 'No capacity orders are recommended within the selected combination of growth, horizon and failure policy.'}</p>
      <p>Run <code>{run.id}</code>{run.provenance.demand_snapshot && <> · Demand <code>{run.provenance.demand_snapshot}</code></>}</p>
    </div>
    {!!rows.length && <div className="table-wrap"><table><thead><tr><th>Order quarter</th><th className="num">Upgrades</th><th className="num">Capacity to add</th><th>First order date</th></tr></thead><tbody>{rows.map(row => <tr key={row.start}><td><strong>{row.label}</strong></td><td className="num">{number(row.upgrades.length)}</td><td className="num">{gbps(row.capacity)}</td><td>{row.upgrades[0].order_by ?? '—'}</td></tr>)}</tbody></table></div>}
    {rows.map(row => <div className="quarter-report-detail" key={row.start}><h4>{row.label}</h4><div className="table-wrap"><table><thead><tr><th>Directed link</th><th>Order by</th><th>Exhaustion</th><th>Driving failure</th><th className="num">Add</th></tr></thead><tbody>{row.upgrades.map(link => <tr key={link.link_id}><td>{link.link_id}</td><td>{link.order_by ?? '—'}</td><td>{link.exhaustion_month ?? '—'}</td><td>{link.driving_failure_id ?? '—'}</td><td className="num">{gbps(link.add_gbps)}</td></tr>)}</tbody></table></div></div>)}
  </section>;
}
