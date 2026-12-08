import { useQuery } from '@tanstack/react-query';
import { Activity, ChartNoAxesCombined, CircleAlert, Database, FlaskConical, LoaderCircle } from 'lucide-react';
import { useEffect, useMemo, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { api } from './api';
import { OperationsIncident } from './OperationsIncident';
import type { CalibrationRow, Configuration, Telemetry, TelemetrySeries, Topology } from './api';
import { date, gbps, number, percent, title } from './format';

export function Loading({ text }: { text: string }) {
  return <div className="panel empty-state" role="status"><LoaderCircle className="spin" size={22}/><p>{text}</p></div>;
}

export function ErrorMessage({ error }: { error: unknown }) {
  return <div className="error" role="alert"><CircleAlert size={17}/><span>{error instanceof Error ? error.message : String(error)}</span></div>;
}

function AnalysisHeading({ title: heading, subtitle, source, badgeLabel = 'Generated series' }: { title: string; subtitle: string; source?: string; badgeLabel?: string }) {
  return <div className="page-heading"><div><h1>{heading}</h1><p>{subtitle}</p></div>{source && <span className="badge"><Database size={14}/> {badgeLabel}</span>}</div>;
}

interface ChartSeries { label: string; values: (number | null)[]; color: string; fill?: boolean; lower?: (number | null)[]; }
function Chart({ series, labels, unit, height = 260 }: { series: ChartSeries[]; labels: string[]; unit: string; height?: number }) {
  const width = 860;
  const margin = { left: 62, top: 11, right: 22, bottom: 38 };
  const points = series.flatMap(line => line.values.filter((value): value is number => value != null));
  const ceiling = Math.max(1, ...points) * 1.10;
  const x = (index: number) => margin.left + index / Math.max(1, labels.length - 1) * (width - margin.left - margin.right);
  const y = (value: number) => height - margin.bottom - Math.max(0, value) / ceiling * (height - margin.top - margin.bottom);
  const ticks = [...new Set([0, Math.floor((labels.length - 1) / 4), Math.floor((labels.length - 1) / 2), Math.floor(3 * (labels.length - 1) / 4), labels.length - 1])];
  return <svg viewBox={`0 0 ${width} ${height}`} className="analysis-chart" role="img" aria-label={`${series.map(item => item.label).join(', ')} over time measured in ${unit}`}>
    {[0, 0.25, 0.5, 0.75, 1].map(ratio => <g key={ratio}><line className="chart-grid" x1={margin.left} x2={width - margin.right} y1={y(ratio * ceiling)} y2={y(ratio * ceiling)}/><text className="chart-label" x={margin.left - 9} y={y(ratio * ceiling)} dy=".33em" textAnchor="end">{number(ratio * ceiling)}</text></g>)}
    {ticks.filter(index => labels[index]).map(index => <text className="chart-label" key={index} x={x(index)} y={height - 13} textAnchor={index === 0 ? 'start' : index === labels.length - 1 ? 'end' : 'middle'}>{labels[index]}</text>)}
    {series.map(line => {
      const valid = line.values.flatMap((value, index) => value == null ? [] : [{ index, value }]);
      if (!valid.length) return null;
      const path = valid.map((point, index) => `${index ? 'L' : 'M'}${x(point.index)},${y(point.value)}`).join(' ');
      const floor = y(0);
      const edge = line.lower?.flatMap((value, index) => value == null ? [] : [`L${x(index)},${y(value)}`]).reverse().join(' ');
      const fill = `${path} ${edge || `L${x(valid.at(-1)!.index)},${floor} L${x(valid[0].index)},${floor}`} Z`;
      return <g key={line.label}>
        {line.fill && <path d={fill} fill={line.color} fillOpacity="0.12"/>}
        <path d={path} fill="none" stroke={line.color} strokeWidth="2.2" vectorEffect="non-scaling-stroke" strokeLinejoin="round" strokeDasharray={line.fill ? '5 4' : undefined}/>
      </g>;
    })}
  </svg>;
}

export function ForecastExplorer(props: { config?: Configuration; topology?: Topology }) {
  const [mode, setMode] = useState<'weekly' | 'long'>('weekly');
  return <>
    <AnalysisHeading title="Forecast explorer" subtitle="Inspect busy-hour demand and test projections before applying planning assumptions."/>
    <div className="segment forecast-mode" aria-label="Forecast type"><button type="button" aria-pressed={mode === 'weekly'} onClick={() => setMode('weekly')}>Weekly backtest</button><button type="button" aria-pressed={mode === 'long'} onClick={() => setMode('long')}>Long-horizon forecast</button></div>
    {mode === 'weekly' ? <WeeklyForecast {...props}/> : <LongHorizonForecast config={props.config}/>}
  </>;
}

function LongHorizonForecast({ config }: { config?: Configuration }) {
  const [service, setService] = useState('media-streaming');
  const [region, setRegion] = useState('APAC');
  const [horizon, setHorizon] = useState(60);
  const data = useQuery({queryKey: ['long-forecast', service, region, horizon], queryFn: () => api.longForecast(service, region, horizon)});
  const result = data.data;
  const history = result?.history ?? [];
  const forecast = result?.forecast ?? [];
  const labels = [...history, ...forecast].map(item => date(item.date));
  const series: ChartSeries[] = [
    {label: 'Generated monthly history', color: '#687eb3', values: [...history.map(item => item.gbps), ...forecast.map(() => null)]},
    {label: 'P50 forecast', color: '#008c85', values: [...history.map((item, index) => index === history.length - 1 ? item.gbps : null), ...forecast.map(item => item.p50_gbps)]},
    {label: 'P10–P90 forecast band', color: '#41b6a8', values: [...history.map(() => null), ...forecast.map(item => item.p90_gbps)], lower: [...history.map(() => null), ...forecast.map(item => item.p10_gbps)], fill: true},
  ];
  return <>
    <div className="panel analytics-filters">
      <label className="field"><span>Service</span><select value={service} onChange={event => setService(event.target.value)}>{(config?.services ?? ['media-streaming']).map(item => <option key={item} value={item}>{title(item)}</option>)}</select></label>
      <label className="field"><span>Region</span><select value={region} onChange={event => setRegion(event.target.value)}>{['APAC', 'US', 'EU'].map(value => <option key={value}>{value}</option>)}</select></label>
      <label className="field"><span>Forecast horizon</span><select value={horizon} onChange={event => setHorizon(Number(event.target.value))}>{[12, 36, 60].map(value => <option key={value} value={value}>{value} months</option>)}</select></label>
    </div>
    {data.error ? <ErrorMessage error={data.error}/> : !result ? <Loading text="Loading fitted monthly demand…"/> : <>
      <section className="panel"><div className="panel-header"><div><h2>Regional busy-hour projection</h2><p>{result.model} · {result.target}</p></div><span className="badge"><Database size={14}/> Generated busy-hour history</span></div>
        <div className="guide-evidence-body"><p><strong>Annual fitted trend</strong> {percent(result.annual_growth_rate)}{result.annual_growth_interval && ` · interval ${percent(result.annual_growth_interval[0])} to ${percent(result.annual_growth_interval[1])}`}</p><p>{result.interval_assumption} The monthly sizing model routes all selected service and regional estimates at once. Different local peak hours can make this stress load higher than the simultaneous network demand.</p></div>
        <div className="chart-legend">{series.map(item => <span key={item.label}><i style={{ background: item.color }}/>{item.label}</span>)}</div><Chart series={series} labels={labels} unit="Gbps"/>
      </section>
      <section className="panel"><div className="panel-header"><div><h2>Monthly forecast backtest</h2><p>Each cutoff is scored against later values in the generated monthly series.</p></div></div><div className="table-wrap"><table><thead><tr><th>Horizon</th><th className="num">Observations</th><th className="num">WAPE</th><th className="num">P90 coverage</th></tr></thead><tbody>{result.backtests.map(item => <tr key={item.horizon_months}><td>{number(item.horizon_months)} months</td><td className="num">{number(item.observations)}</td><td className="num">{percent(item.wape)}</td><td className="num">{percent(item.p90_coverage)}</td></tr>)}</tbody></table></div></section>
    </>}
  </>;
}

function WeeklyForecast({ config, topology }: { config?: Configuration; topology?: Topology }) {
  const [service, setService] = useState('media-streaming');
  const [horizon, setHorizon] = useState(12);
  const [source, setSource] = useState('');
  const [target, setTarget] = useState('');
  const [advanced, setAdvanced] = useState(false);
  const data = useQuery({ queryKey: ['forecasts', service, horizon, source, target, advanced], queryFn: () => api.forecast(service, horizon, source, target, advanced), enabled: (!source && !target) || Boolean(source && target && source !== target) });
  const result = data.data;
  const validPair = (!source && !target) || Boolean(source && target && source !== target);
  const history = result?.history.slice(-52) ?? [];
  const predicted = result?.forecast ?? [];
  const series: ChartSeries[] = [
    { label: 'Generated weekly history', values: [...history.map(row => row.gbps), ...predicted.map(() => null)], color: '#687eb3' },
    { label: 'P50 forecast', values: [...history.map((row, index) => index === history.length - 1 ? row.gbps : null), ...predicted.map(row => row.p50_gbps)], color: '#008c85' },
    { label: 'P90 upper forecast', values: [...history.map(() => null), ...predicted.map(row => row.p90_gbps)], color: '#41b6a8', fill: true, lower: [...history.map(() => null), ...predicted.map(row => row.p50_gbps)] },
  ];
  const labels = [...history, ...predicted].map(row => date(row.date));
  return <>
    <div className="panel analytics-filters">
      <label className="field"><span>Service</span><select value={service} onChange={event => setService(event.target.value)}>{(config?.services ?? ['media-streaming']).map(item => <option key={item} value={item}>{title(item)}</option>)}</select></label>
      <label className="field"><span>Forecast horizon</span><select value={horizon} onChange={event => setHorizon(Number(event.target.value))}>{[1, 4, 12, 26].map(item => <option key={item} value={item}>{item} {item === 1 ? 'week' : 'weeks'}</option>)}</select></label>
      {[['Source site', source, setSource], ['Destination site', target, setTarget]].map(([label, value, setter]) => <label key={label as string} className="field"><span>{label as string}</span><select value={value as string} onChange={event => (setter as (value: string) => void)(event.target.value)}><option value="">All sites</option>{topology?.sites.map(site => <option value={site.id} key={site.id}>{site.id} · {site.name}</option>)}</select></label>)}
      <label className="checkbox-label analytics-advanced"><input type="checkbox" checked={advanced} onChange={event => setAdvanced(event.target.checked)}/> Include Holt-Winters and gradient boosting</label>
    </div>
    {!validPair ? <p role="status" className="panel empty-state">Select two different sites to view a pair, or clear both to view the service aggregate.</p> : data.isError ? <ErrorMessage error={data.error}/> : !result ? <Loading text="Loading the forecast and backtest results…"/> : <>
      <section className="panel"><div className="panel-header"><div><h2>Weekly busy-hour demand</h2><p>Rates in Gbps. The weekly generator applies trend, seasonality and seeded variation to the selected demand.</p></div><span className="badge"><ChartNoAxesCombined size={14}/> {title(result.selected_model)}</span></div>
        <div className="chart-legend">{series.map(item => <span key={item.label}><i style={{ background: item.color }}/>{item.label}</span>)}</div>
        <Chart series={series} labels={labels} unit="Gbps"/>
      </section>
      <section className="panel"><div className="panel-header"><div><h2>Rolling backtest</h2><p>Lower WAPE indicates smaller absolute error relative to observed demand.</p></div></div>
        <div className="table-wrap"><table><thead><tr><th>Model</th><th>Horizon</th><th className="num">WAPE</th><th className="num">Bias</th><th className="num">Peak WAPE</th><th className="num">P90 coverage</th><th className="num">Predictions</th></tr></thead><tbody>{result.backtests.map(row => <tr key={`${row.model}-${row.horizon_weeks}`} className={row.model === result.selected_model && row.horizon_weeks === horizon ? 'highlight-row' : undefined}><td><strong>{title(row.model)}</strong></td><td>{row.horizon_weeks} wk</td><td className="num">{percent(row.wape)}</td><td className="num">{percent(row.bias)}</td><td className="num">{percent(row.peak_wape)}</td><td className="num">{percent(row.coverage_p90)}</td><td className="num">{row.samples}</td></tr>)}</tbody></table></div>
      </section>
    </>}
  </>;
}

function Heatmap({ rows, timestamps, scaled, select, selected }: { rows: TelemetrySeries[]; timestamps: string[]; scaled: boolean; select: (row: string) => void; selected: string }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [hover, setHover] = useState('');
  const rowHeight = 8;
  const columnWidth = 10;
  const color = (value: number) => {
    const normalized = Math.max(0, Math.min(1, scaled ? (value - 0.5) / 1.5 : value));
    if (normalized > 0.82) return '#e78161';
    if (normalized > 0.68) return '#e9ad64';
    return `hsl(${187 - normalized * 27} ${38 + normalized * 18}% ${96 - normalized * 57}%)`;
  };
  useEffect(() => {
    const context = canvas.current?.getContext('2d');
    if (!context) return;
    context.clearRect(0, 0, context.canvas.width, context.canvas.height);
    rows.forEach((row, y) => (scaled ? row.scaled : row.values).forEach((value, x) => {
      context.fillStyle = color(value);
      context.fillRect(x * columnWidth, y * rowHeight, columnWidth - 1, rowHeight - 1);
      if (row.anomaly_indices.includes(x)) { context.fillStyle = '#422d68'; context.fillRect(x * columnWidth + 3, y * rowHeight + 2, 3, 3); }
    }));
  });
  const coords = (event: React.MouseEvent<HTMLCanvasElement>) => {
    const bounds = event.currentTarget.getBoundingClientRect();
    const column = Math.floor((event.clientX - bounds.left) * timestamps.length / bounds.width);
    const row = Math.floor((event.clientY - bounds.top) * rows.length / bounds.height);
    return { column, value: rows[row] };
  };
  return <>
    <div className="heatmap-layout">
      <div className="heatmap-axis" aria-label="Data rows">{rows.map(row => <button className={selected === row.id ? 'active' : undefined} type="button" key={row.id} onClick={() => select(row.id)} title={row.label}>{row.label}</button>)}</div>
      <canvas ref={canvas} aria-label="Utilization heatmap. Choose a row from the adjacent list for details." role="img" width={timestamps.length * columnWidth} height={rows.length * rowHeight} style={{ height: rows.length * rowHeight }}
        onClick={event => { const { value } = coords(event); if (value) select(value.id); }}
        onMouseMove={event => { const { column, value } = coords(event); setHover(value && timestamps[column] ? `${value.label} · ${new Date(timestamps[column]).toLocaleTimeString('en-US', {timeZone:'UTC', hour:'2-digit', minute:'2-digit'})} UTC · ${scaled ? `${number(value.scaled[column])}× median` : percent(value.values[column])}` : ''); }} onMouseLeave={() => setHover('')}/>
    </div>
    <div className="heatmap-tooltip">{hover || (scaled ? 'Each row is scaled to its own median. Purple dots mark detected anomalies.' : 'Colors show utilization by link and timestamp. Purple dots mark detected anomalies.')}</div>
  </>;
}

function ApplicationHealth({ telemetry }: { telemetry: Telemetry }) {
  const [region, setRegion] = useState(telemetry.applications[0]?.region ?? '');
  const application = telemetry.applications.find(item => item.region === region);
  const values = application?.values ?? [];
  const labels = values.map(value => `${value.timestamp.slice(11, 16)} UTC`);
  const last = values.at(-1);
  const link = telemetry.series.find(item => item.id === application?.series_id);
  return <div className="analytics-split">
    <section className="panel">
      <div className="panel-header"><div><h2>Application impact</h2><p>{application ? `${title(application.service)} · ${link?.label ?? application.series_id}` : 'Linked service and interface series'}</p></div><label className="field"><span>Service region</span><select value={region} onChange={event => setRegion(event.target.value)}>{telemetry.applications.map(item => <option key={item.region}>{item.region}</option>)}</select></label></div>
      {last && <div className="chart-legend"><span><i style={{background:'#008c85'}}/> P95 latency</span><span><i style={{background:'#7185b3'}}/> P99 latency</span><span>{number(last.requests_per_second)} requests/s · {percent(last.error_rate)} errors at last sample</span></div>}
      <Chart height={160} unit="milliseconds" labels={labels} series={[{ label: 'P95 latency', color: '#008c85', values: values.map(value => value.p95_ms) }, { label:'P99 latency', color: '#7185b3', values:values.map(value => value.p99_ms) }]}/>
      <div className="chart-legend"><span><i style={{background:'#ba6d30'}}/> Correlated link utilization</span></div>
      <Chart height={140} unit="percent" labels={labels} series={[{ label: 'Link utilization', color: '#ba6d30', values:values.map(value => value.utilization * 100) }]}/>
    </section>
    <section className="panel"><div className="panel-header"><div><h2>Counter data quality</h2><p>Checks from a fixture with rollovers and missed polls.</p></div></div><div className="configure-body"><dl className="detail-list">{Object.entries(telemetry.health).map(([key, value]) => <div key={key}><dt>{title(key)}</dt><dd>{number(value)}</dd></div>)}</dl></div></section>
  </div>;
}

export function TelemetryExplorer() {
  const data = useQuery({ queryKey: ['telemetry'], queryFn: api.telemetry });
  const [scaled, setScaled] = useState(false);
  const [cluster, setCluster] = useState('');
  const [selected, setSelected] = useState('');
  const telemetry = data.data;
  const groups = useMemo(() => [...new Set(telemetry?.series.map(row => String(row.cluster)) ?? [])].sort(), [telemetry]);
  const rows = telemetry?.series.filter(row => !cluster || String(row.cluster) === cluster).toSorted((a, b) => String(a.cluster).localeCompare(String(b.cluster)) || a.label.localeCompare(b.label)) ?? [];
  const active = rows.find(row => row.id === selected) ?? rows[0];
  const multiples = active ? [active, ...rows.filter(row => row.cluster === active.cluster && row.id !== active.id).slice(0, 2)] : [];
  return <>
    <AnalysisHeading title="Telemetry" subtitle="Each heatmap row is one direction from the baseline map. Its five-minute values come from a local-time load curve, seeded variation and injected incidents." source="planner/monitor/demo.py" badgeLabel="Interface replay"/>
    {data.isError ? <ErrorMessage error={data.error}/> : !telemetry ? <Loading text="Loading telemetry…"/> : <>
      <div className="metrics-grid three">{[['Detection precision', percent(telemetry.scoring.precision)], ['Detection recall', percent(telemetry.scoring.recall)], ['Median detection time', telemetry.scoring.median_detection_minutes == null ? '—' : `${number(telemetry.scoring.median_detection_minutes)} min`]].map(([label, value]) => <div className="panel metric" key={label}><span className="metric-icon teal"><Activity size={17}/></span><div><div className="metric-label">{label}</div><div className="metric-value">{value}</div></div></div>)}</div>
      <section className="panel"><div className="panel-header"><div><h2>Link utilization heatmap</h2><p>{rows.length} series · {telemetry.timestamps.length} samples · clustered by shape</p></div><div className="row-actions">
        <label className="sr-only" htmlFor="telemetry-cluster">Telemetry cluster</label><select id="telemetry-cluster" value={cluster} onChange={event => setCluster(event.target.value)}><option value="">All clusters</option>{groups.map(group => <option key={group} value={group}>{title(group)}</option>)}</select>
        <div className="segment"><button type="button" aria-pressed={!scaled} onClick={() => setScaled(false)}>Raw</button><button type="button" aria-pressed={scaled} onClick={() => setScaled(true)}>Scaled</button></div>
      </div></div><Heatmap rows={rows} scaled={scaled} timestamps={telemetry.timestamps} select={setSelected} selected={active?.id ?? ''}/></section>
      <section className="panel"><div className="panel-header"><div><h2>Cluster detail</h2><p>{active?.label ?? 'Select a link'} · Original utilization (%)</p></div></div><div className="small-multiples">{multiples.map(row => <div key={row.id}><h3>{row.label}</h3><Chart height={125} series={[{ label: row.label, values: row.values.map(value => value * 100), color: '#008c85' }]} unit="percent" labels={telemetry.timestamps.map(timestamp => `${timestamp.slice(11, 16)} UTC`)}/></div>)}</div></section>
      <OperationsIncident/>
      <ApplicationHealth telemetry={telemetry}/>
      <section className="panel"><div className="panel-header"><div><h2>Detected incidents</h2><p>{telemetry.scoring.true_positives} true positives · {telemetry.scoring.false_positives} false positives · {telemetry.scoring.false_negatives} missed incidents</p></div></div>
        <div className="table-wrap"><table><thead><tr><th>Detection</th><th>Series</th><th>Severity</th><th>First detected</th></tr></thead><tbody>{telemetry.alerts.slice(0, 20).map(alert => <tr key={alert.id}><td>{alert.label}</td><td><code>{alert.series_id}</code></td><td>{title(alert.severity)}</td><td>{alert.detected_at.replace('T', ' ')}</td></tr>)}</tbody></table></div>
      </section>
    </>}
  </>;
}

function Scatter({ rows, selected, onSelect }: { rows: CalibrationRow[]; selected: string; onSelect: (id: string) => void }) {
  const max = Math.max(1, ...rows.flatMap(row => [row.measured_gbps, row.modeled_gbps, row.calibrated_gbps])) * 1.10;
  const x = (value: number) => 55 + value / max * 495;
  const y = (value: number) => 244 - value / max * 213;
  return <svg viewBox="0 0 585 285" className="analysis-chart scatter" role="img" aria-label="Fixture rates versus modeled and calibrated traffic in gigabits per second">
    {[0, 0.25, 0.5, 0.75, 1].map(tick => <g key={tick}><line x1={x(0)} x2={x(max)} y1={y(tick * max)} y2={y(tick * max)} className="chart-grid"/><text x={x(0) - 8} y={y(tick * max)} dy=".3em" textAnchor="end" className="chart-label">{number(tick * max)}</text><text x={x(tick * max)} y={y(0) + 17} textAnchor="middle" className="chart-label">{number(tick * max)}</text></g>)}
    <line x1={x(0)} x2={x(max)} y1={y(0)} y2={y(max)} stroke="#94a9b8" strokeDasharray="4 4"/>
    <text className="chart-label" x="10" y="20">Model (Gbps)</text><text className="chart-label" x="550" y="283" textAnchor="end">Fixture (Gbps)</text>
    {rows.map(row => <g tabIndex={0} aria-label={`Calibration for ${row.link_id}`} role="button" key={row.link_id} onClick={() => onSelect(row.link_id)} onKeyDown={event => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); onSelect(row.link_id); } }} className="scatter-point" aria-pressed={selected === row.link_id}>
      <title>{row.link_id}: original {gbps(row.modeled_gbps)}, calibrated {gbps(row.calibrated_gbps)}, fixture {gbps(row.measured_gbps)}</title>
      <circle cx={x(row.measured_gbps)} cy={y(row.modeled_gbps)} r={selected === row.link_id ? 7 : 4} fill="#7185b3" opacity=".85"/><circle cx={x(row.measured_gbps)} cy={y(row.calibrated_gbps)} r={selected === row.link_id ? 7 : 4} fill="#008c85" opacity=".85"/>
    </g>)}
  </svg>;
}

export function CalibrationExplorer() {
  const data = useQuery({ queryKey: ['calibration'], queryFn: api.calibration });
  const [selected, setSelected] = useState('');
  const result = data.data;
  const ranking = result?.rows.toSorted((a, b) => b.error - a.error) ?? [];
  const link = ranking.find(row => row.link_id === selected) ?? ranking[0];
  let body: ReactNode;
  if (data.isError) body = <ErrorMessage error={data.error}/>;
  else if (!result) body = <Loading text="Loading calibration and outage replay…"/>;
  else body = <>
    <div className="metrics-grid three">{[['Initial median error', percent(result.median_error)], ['Calibrated median error', percent(result.calibrated_median_error)], ['Links replayed', number(result.outage_replay.length)]].map(([label, value]) => <div className="panel metric" key={label}><span className="metric-icon teal"><FlaskConical size={17}/></span><div><div className="metric-label">{label}</div><div className="metric-value">{value}</div></div></div>)}</div>
    <div className="analytics-split">
      <section className="panel"><div className="panel-header"><div><h2>Modeled vs. fixture rates</h2><p>The diagonal marks agreement with the four reference rates set in the calibration example.</p></div></div><div className="chart-legend"><span><i style={{background:'#7185b3'}}/> Equal split</span><span><i style={{background:'#008c85'}}/> Calibrated split</span></div><Scatter rows={ranking} selected={link?.link_id ?? ''} onSelect={setSelected}/></section>
      <section className="panel"><div className="panel-header"><div><h2>Link error</h2><p>The example assigns 364 flows to the east path and 136 to the west. That split sends 72.8% of the offered demand east.</p></div></div>{link && <div className="configure-body"><label className="field"><span>Directed link</span><select value={link.link_id} onChange={event => setSelected(event.target.value)}>{ranking.map(row => <option value={row.link_id} key={row.link_id}>{row.link_id}</option>)}</select></label><dl className="detail-list"><div><dt>Fixture rate</dt><dd>{gbps(link.measured_gbps)}</dd></div><div><dt>Equal split</dt><dd>{gbps(link.modeled_gbps)} · {percent(link.error)} error</dd></div><div><dt>Calibrated</dt><dd>{gbps(link.calibrated_gbps)} · {percent(link.calibrated_error)} error</dd></div></dl></div>}</section>
    </div>
    <section className="panel"><div className="panel-header"><div><h2>Fiber outage replay</h2><p>The example assigns 0 Gbps on the two disabled links and sets the two surviving reference rates to 159.4 and 160.6 Gbps.</p></div></div><div className="table-wrap"><table><thead><tr><th>Directed link</th><th className="num">Modeled traffic</th><th className="num">Fixture rate</th></tr></thead><tbody>{result.outage_replay.map(row => <tr key={row.link_id}><td><code>{row.link_id}</code></td><td className="num">{gbps(row.modeled_gbps)}</td><td className="num">{gbps(row.measured_gbps)}</td></tr>)}</tbody></table></div></section>
  </>;
  return <><AnalysisHeading title="Calibration" subtitle="Four links illustrate how the assumed flow split changes predicted load. The flow counts and reference rates are specified in the example code." source={result?.source} badgeLabel="Calibration illustration"/>{body}</>;
}
