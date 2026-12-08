import { ArrowRight, CircleCheck, CircleHelp, GitBranch, LoaderCircle, Send } from 'lucide-react';
import { useState } from 'react';
import type { FormEvent } from 'react';
import type { Configuration, Options, RequestInput, RequestProposal, RequestResult, Run, Scenario, Topology } from './api';
import { api } from './api';
import { ErrorMessage } from './Analytics';
import { defaultOptions, SimulationFields } from './Controls';
import { launchRequest } from './Guides';
import { date, gbps, title } from './format';
import { CapacityTable, RunMetrics } from './Results';

type FormValues = Pick<RequestInput, 'source' | 'target' | 'service' | 'extra_gbps' | 'start_month'>;

export function RequestMode({ topology, config, scenario, ensureScenario, inspectRun, isLaunch }: {
  topology: Topology;
  config: Configuration;
  scenario?: Scenario;
  ensureScenario: () => Promise<Scenario>;
  inspectRun: (run: Run, comparatorId: string) => void;
  isLaunch?: boolean;
}) {
  const first = topology.sites.find(site => site.id === 'SJC') ?? topology.sites[0];
  const second = topology.sites.find(site => site.id === 'ICN') ?? topology.sites[1];
  const [fields, setFields] = useState<FormValues>(() => {
    const start = new Date(`${config.start_month}-01T00:00:00Z`);
    start.setUTCMonth(start.getUTCMonth() + 6);
    return isLaunch ? { source: launchRequest.source, target: launchRequest.target, service: launchRequest.service, extra_gbps: launchRequest.extra_gbps, start_month: start.toISOString().slice(0, 7) }
      : {source: first?.id ?? '', target: second?.id ?? '', service: 'media-streaming', extra_gbps: 100, start_month: config.start_month };
  });
  const [options, setOptions] = useState<Options>(isLaunch ? launchRequest.options : defaultOptions);
  const [result, setResult] = useState<RequestResult>();
  const [text, setText] = useState('');
  const [proposal, setProposal] = useState<RequestProposal>();
  const [parsing, setParsing] = useState(false);
  const [parseError, setParseError] = useState<unknown>(null);
  const triedRequest = proposal?.proposal;
  const { start_month: runStart, ...plan } = options;

  async function propose(event: FormEvent) {
    event.preventDefault();
    setParseError(null);
    setProposal(undefined);
    setParsing(true);
    try { setProposal(await api.parseRequest({ ...plan, text: text.trim(), scenario_id: scenario?.id, run_start_month: runStart })); }
    catch (reason) { setParseError(reason); }
    finally { setParsing(false); }
  }

  // Review only fills the demand form. The operator submits the proposed change with Evaluate request.
  function applyProposal() {
    if (!triedRequest) return;
    const { source, target, service, extra_gbps, start_month } = triedRequest;
    setFields({ source, target, service, extra_gbps, start_month });
    setStale(true);
    setProposal(undefined);
    document.getElementById('demand-request')?.focus();
  }
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [stale, setStale] = useState(false);
  const setField = <K extends keyof FormValues>(key: K, value: FormValues[K]) => { setFields(current => ({ ...current, [key]: value })); setStale(true); };
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    if (fields.source === fields.target) { setError(new Error('Choose two different sites.')); return; }
    setBusy(true);
    try {
      const active = await ensureScenario();
      setResult(await api.request({ ...plan, ...fields, run_start_month: runStart, scenario_id: active.id }));
      setStale(false);
    } catch (reason) {
      setError(reason);
    } finally { setBusy(false); }
  };
  return <>
    <div className="page-heading"><div><h1>Request mode</h1><p>Check a planned traffic increase against the capacity and failures the backbone must support.</p></div><span className="badge"><GitBranch size={14}/> {scenario?.name ?? 'Baseline topology'}</span></div>
    <section className="panel request-phrase" aria-labelledby="request-phrase-heading">
      <div className="panel-header"><div><h2 id="request-phrase-heading">Describe a request</h2><p>Enter a source, destination, service, bandwidth and month. Review the proposed fields before evaluating.</p></div></div>
      <form className="configure-body" onSubmit={propose}>
        <label className="field"><span>Plain-English demand request</span><textarea maxLength={500} rows={2} required disabled={parsing} value={text} onChange={event => { setText(event.target.value); setProposal(undefined); setParseError(null); }} placeholder="Add 400 Gbps of media streaming from Seattle to Tokyo starting July 2027."/></label>
        <button className="button secondary" type="submit" disabled={parsing || busy || !text.trim()}>{parsing ? <LoaderCircle className="spin" size={16}/> : <ArrowRight size={15}/>} {parsing ? 'Interpreting request…' : 'Review proposed request'}</button>
        {parseError != null && <ErrorMessage error={parseError}/>}
        {proposal && <div className="parse-preview" aria-live="polite">
          {triedRequest ? <><p><strong>Proposed request</strong> {triedRequest.source} → {triedRequest.target} · {title(triedRequest.service)} · +{gbps(triedRequest.extra_gbps)} · {date(triedRequest.start_month)}</p><button type="button" className="text-button" onClick={applyProposal} disabled={busy}>Use proposed fields <ArrowRight size={14}/></button></>
            : <><strong>Request needs clarification</strong><ul>{proposal.issues.map(item => <li key={`${item.field}-${item.message}`}>{item.message}</li>)}</ul></>}
        </div>}
      </form>
    </section>
    {error != null && <ErrorMessage error={error}/>}
    <div className="request-grid">
      <form className="panel" onSubmit={submit}>
        <div className="panel-header"><div><h2 id="demand-request" tabIndex={-1}>Demand request</h2><p>Enter sustained incremental traffic on a directed site pair.</p></div></div>
        <div className="configure-body request-fields">
          <div className="form-grid">
            <label className="field"><span>Source site</span><select value={fields.source} onChange={event => setField('source', event.target.value)}>{topology.sites.map(site => <option key={site.id} value={site.id}>{site.id} · {site.name}</option>)}</select></label>
            <label className="field"><span>Destination site</span><select value={fields.target} onChange={event => setField('target', event.target.value)}>{topology.sites.map(site => <option key={site.id} value={site.id}>{site.id} · {site.name}</option>)}</select></label>
          </div>
          <label className="field"><span>Service</span><select value={fields.service} onChange={event => setField('service', event.target.value)}>{config.services.map(service => <option key={service} value={service}>{title(service)}</option>)}</select></label>
          <div className="form-grid"><label className="field"><span>Additional demand (Gbps)</span><input type="number" required min="0.001" step="any" value={fields.extra_gbps || ''} onChange={event => setField('extra_gbps', Number(event.target.value))}/></label><label className="field"><span>Start month</span><input type="month" required min={config.start_month} value={fields.start_month} onChange={event => setField('start_month', event.target.value)}/></label></div>
          <details className="request-assumptions" open={isLaunch || undefined}><summary>Planning assumptions</summary><div><SimulationFields config={config} options={options} onChange={value => { setOptions(value); setStale(true); }}/></div></details>
          <button className="button primary run-button" type="submit" disabled={busy}>{busy ? <LoaderCircle className="spin" size={17}/> : <Send size={16}/>} {busy ? 'Evaluating request…' : 'Evaluate request'}{!busy && <ArrowRight className="button-arrow" size={16}/>}</button>
        </div>
      </form>
      <section className="panel" aria-live="polite">
        <div className="panel-header"><div><h2>Request decision</h2><p>Compared with the same topology and planning assumptions before this request.</p></div></div>
        {!result ? <div className="empty-state request-empty"><CircleHelp size={28}/><p>Submit a demand request to see if it fits.</p></div> : <div className="configure-body request-answer">
          <span className={`decision ${result.fits ? 'fits' : 'blocked'}`}>{result.fits ? <CircleCheck size={18}/> : <CircleHelp size={18}/>} {result.fits ? 'Fits within capacity' : 'Does not fit as requested'}</span>
          {stale && <p className="edit-status">These results are from the previous request.</p>}
          <p>{result.explanation}</p>
          <dl className="detail-list"><div><dt>Additional stranded demand</dt><dd>{gbps(result.additional_stranded_gbps)}</dd></div><div><dt>Affected links</dt><dd>{result.affected_links.length}</dd></div></dl>
          <button type="button" className="button secondary" onClick={() => inspectRun(result.run, result.baseline_run_id)}>Inspect this run <ArrowRight size={16}/></button>
        </div>}
      </section>
    </div>
    {result && <><RunMetrics run={result.run}/><section className="panel"><div className="panel-header"><div><h2>Affected capacity plan</h2><p>Links whose plan changed after adding the requested traffic.</p></div></div><CapacityTable rows={result.affected_links} links={topology.links}/></section></>}
  </>;
}
