import { useEffect, useRef, useState } from 'react';
import type { FormEvent, ReactNode } from 'react';
import { ArrowRight, ChevronRight, GitBranch, Link2, LoaderCircle, PencilLine, Plus, Radar, X } from 'lucide-react';
import type { Configuration, Edits, Link, Options, RunJob, Scenario, Site, Topology } from './api';
import { date, gbps, number, percent, title } from './format';

export const defaultOptions: Options = { growth_case: 'expected', failure_sets: ['n1-links', 'fiber-cuts'], horizon_months: 36 };

export function SimulationFields({ config, options, onChange, showRunStart }: { config?: Configuration; options: Options; onChange: (options: Options) => void; showRunStart?: boolean }) {
  const failureSets = config?.failure_sets ?? [];
  const growth = config?.growth_cases.find(value => value.id === options.growth_case);
  const overrides = Object.entries(options.service_growth ?? {});
  const standardHorizons = [12, 36, 60];
  return <>
    <label className="field"><span>Demand growth</span><select value={options.growth_case} onChange={event => onChange({ ...options, growth_case: event.target.value })}>
      {(config?.growth_cases ?? [{ id: 'expected', label: 'Expected growth' }]).map(value => <option key={value.id} value={value.id}>{value.label}</option>)}
    </select>{growth?.description && <small className="configuration-note">{growth.description}</small>}</label>
    <p className="configuration-note">Each month places all regions’ demand on the network together. Regional busy hours can occur at different UTC times.</p>
    {overrides.length > 0 && <div className="configuration-note override-note"><p><strong>Annual service overrides</strong></p><ul>{overrides.map(([service, rate]) => <li key={service}>{title(service)} {percent(rate)}</li>)}</ul><button type="button" className="text-button" onClick={() => onChange({ ...options, service_growth: undefined })}>Clear overrides</button></div>}
    {showRunStart && <label className="field"><span>Run start month</span><input type="month" min={config?.start_month} value={options.start_month ?? config?.start_month ?? ''} onChange={event => onChange({ ...options, start_month: event.target.value || undefined })}/></label>}
    <fieldset className="field horizon-field"><legend>Planning horizon</legend><div className="segment horizon">
      {standardHorizons.map(months => <button key={months} type="button" aria-pressed={options.horizon_months === months} onClick={() => onChange({ ...options, horizon_months: months })}>{months / 12} {months === 12 ? 'year' : 'years'}</button>)}
    </div>{!standardHorizons.includes(options.horizon_months) && <small className="configuration-note">Saved horizon: {number(options.horizon_months)} months from {date(options.start_month ?? config?.start_month)}.</small>}</fieldset>
    <fieldset className="field failures"><legend>Failure tests</legend>
      {failureSets.slice(0, 2).map(value => <label key={value.id} className="checkbox-label"><input type="checkbox" checked={options.failure_sets.includes(value.id)} onChange={event => onChange({ ...options, failure_sets: event.target.checked ? [...options.failure_sets, value.id] : options.failure_sets.filter(id => id !== value.id) })}/>{value.label}</label>)}
      {failureSets.length > 2 && <details><summary><ChevronRight size={13}/> More failure cases</summary><div className="extra-failures">{failureSets.slice(2).map(value => <label key={value.id} className="checkbox-label"><input type="checkbox" checked={options.failure_sets.includes(value.id)} onChange={event => onChange({ ...options, failure_sets: event.target.checked ? [...options.failure_sets, value.id] : options.failure_sets.filter(id => id !== value.id) })}/>{value.label}</label>)}</div></details>}
    </fieldset>
  </>;
}

export function ScenarioControls({ config, options, setOptions, scenario, selected, onEdit, onRun, busy, disabled, stale, job, jobError, recoverJob }: {
  config?: Configuration;
  options: Options;
  setOptions: (options: Options) => void;
  scenario?: Scenario;
  selected?: Link;
  onEdit: () => void;
  onRun: () => void;
  busy: boolean;
  disabled: boolean;
  stale: boolean;
  job?: RunJob;
  jobError?: Error | null;
  recoverJob: () => void;
}) {
  const edits = scenario?.edits;
  const jobText = job?.state === 'queued' ? 'Waiting for a worker…' : job?.state === 'succeeded' ? 'Loading saved results…' : 'Running simulation…';
  const editCount = (edits?.links?.length ?? 0) + (edits?.add_links?.length ?? 0) + (edits?.add_sites?.length ?? 0);
  return <aside className="panel configure" id="scenario-controls" aria-labelledby="scenario-heading">
    <div className="panel-header config-header"><div><div className="scenario-title"><GitBranch size={18}/><h2 id="scenario-heading">Scenario controls</h2></div><p>{scenario?.name ?? 'Based on the baseline topology'}</p></div></div>
    <div className="configure-body">
      <SimulationFields config={config} options={options} onChange={setOptions} showRunStart/>
      <div className="configuration-separator"/>
      <div className="config-edit"><div><strong>Topology edits</strong><p>{editCount ? `${editCount} saved ${editCount === 1 ? 'edit' : 'edits'}` : 'No changes on this branch'}</p></div>
        <button className="button secondary compact" type="button" onClick={onEdit} disabled={busy || disabled}><PencilLine size={14}/> Edit topology</button>
      </div>
      {selected && <div className="selected-link"><Link2 size={15}/><span><strong>{selected.source} → {selected.target}</strong><small>{gbps(selected.capacity_gbps)} · Cost {number(selected.cost)}{!selected.enabled ? ' · Disabled' : ''}</small></span><button type="button" onClick={onEdit} className="text-button" disabled={busy}>Edit</button></div>}
      <button className="button primary run-button" type="button" onClick={onRun} disabled={busy || disabled}>
        {busy ? <LoaderCircle className="spin" size={17}/> : <Radar size={17}/>} {busy ? jobText : 'Run simulation'}{!busy && <ArrowRight className="button-arrow" size={16}/>}
      </button>
      {job && busy && <div className="job-progress" role="status"><progress max={1} value={job.progress} aria-label="Simulation progress"/><span>{number(Math.round(job.progress * 100))}% · Attempt {job.attempts || 1}</span></div>}
      {jobError && <div className="error" role="alert"><span>{jobError.message} <button className="text-button" type="button" onClick={recoverJob}>Retry status check</button></span></div>}
      {stale && <p className="edit-status" role="status">Rerun to include the saved topology edits.</p>}
    </div>
  </aside>;
}

function Dialog({ children, onClose }: { children: ReactNode; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => dialog.current?.showModal(), []);
  return <dialog className="edit-dialog" ref={dialog} onCancel={event => { event.preventDefault(); onClose(); }} aria-labelledby="edit-heading">
    <div className="dialog-header"><h2 id="edit-heading">Edit scenario topology</h2><button type="button" onClick={onClose} className="icon-button" aria-label="Close topology editor"><X size={19}/></button></div>
    {children}
  </dialog>;
}

export function TopologyEditor({ topology, selected, onClose, onSave }: { topology: Topology; selected?: Link; onClose: () => void; onSave: (edits: Edits) => Promise<boolean> }) {
  const [tab, setTab] = useState<'edit' | 'link' | 'site'>('edit');
  const [linkId, setLinkId] = useState(selected?.id ?? topology.links[0]?.id ?? '');
  const [submitting, setSubmitting] = useState(false);
  const [invalid, setInvalid] = useState('');
  const link = topology.links.find(value => value.id === linkId);
  const members = link?.physical_id ? topology.links.filter(item => item.physical_id === link.physical_id) : [];
  const reverse = members.length === 2 && link
    ? members.find(item => item.source === link.target && item.target === link.source && item.kind === link.kind)
    : undefined;
  const save = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const string = (key: string) => String(data.get(key) ?? '').trim();
    const numeric = (key: string) => Number(string(key));
    let edits: Edits;
    setInvalid('');
    if (tab === 'edit' && link) {
      const capacity = numeric('capacity');
      const updatedLinks: NonNullable<Edits['links']> = [
        { id: link.id, capacity_gbps: capacity, cost: numeric('cost'), enabled: data.has('enabled') },
      ];
      if (reverse && data.has('bothDirections') && capacity !== reverse.capacity_gbps) {
        updatedLinks.push({ id: reverse.id, capacity_gbps: capacity });
      }
      edits = { links: updatedLinks };
    } else if (tab === 'link') {
      const source = string('source');
      const target = string('target');
      const id = string('id');
      if (source === target) { setInvalid('Choose two different sites.'); return; }
      const groups = [...new Set(string('srlgs').split(',').map(name => name.trim()).filter(Boolean))];
      const add: Link = { id, source, target, capacity_gbps: numeric('capacity'), cost: numeric('cost'), kind: string('kind'), physical_id: id, srlgs: groups, enabled: true, latency_ms: numeric('latency') };
      edits = { add_links: data.has('reverse') ? [add, { ...add, source: target, target: source, id: `${id}-REV` }] : [add] };
    } else {
      const add: Site = { id: string('id'), name: string('name'), region: string('region'), lat: numeric('latitude'), lon: numeric('longitude'), timezone: string('timezone'), role: string('role') };
      edits = { add_sites: [add] };
    }
    setSubmitting(true);
    try {
      if (await onSave(edits)) onClose();
    } catch (error) {
      setInvalid(error instanceof Error ? error.message : 'Unable to save the topology edit.');
    } finally {
      setSubmitting(false);
    }
  };

  return <Dialog onClose={onClose}>
    <div className="tabs dialog-tabs" aria-label="Topology editing action">
      {(['edit', 'link', 'site'] as const).map((value, index) => <button key={value} type="button" disabled={submitting} aria-pressed={tab === value} onClick={() => { setTab(value); setInvalid(''); }}>{['Edit link', 'Add link', 'Add site'][index]}</button>)}
    </div>
    <form className="edit-form" key={`${tab}-${linkId}`} onSubmit={save}>
      {tab === 'edit' && <>
        <label className="field"><span>Directed link</span><select aria-label="Edit link" value={linkId} onChange={event => setLinkId(event.target.value)}>{topology.links.map(item => <option key={item.id} value={item.id}>{item.id} · {item.source} → {item.target}</option>)}</select></label>
        {link && <><div className="form-grid"><label className="field"><span>Capacity (Gbps)</span><input key={link.id} name="capacity" type="number" required min="0.001" step="any" defaultValue={link.capacity_gbps}/></label><label className="field"><span>Routing cost</span><input name="cost" type="number" required min="0.001" step="any" defaultValue={link.cost}/></label></div>
          {reverse && <label className="checkbox-label"><input name="bothDirections" type="checkbox" defaultChecked={link.capacity_gbps === reverse.capacity_gbps}/> Set capacity on both directions of {link.physical_id}</label>}
          <label className="checkbox-label"><input name="enabled" type="checkbox" defaultChecked={link.enabled}/> Link enabled</label>
          <p className="form-note">Routing cost and enabled status apply to the selected direction.</p></>}
      </>}
      {tab === 'link' && <>
        <label className="field"><span>Link ID</span><input name="id" required maxLength={60} placeholder="SJC-NRT-NEW"/></label>
        <div className="form-grid">{['source', 'target'].map((name, index) => <label key={name} className="field"><span>{index ? 'Destination site' : 'Source site'}</span><select name={name} defaultValue={topology.sites[index]?.id}>{topology.sites.map(site => <option key={site.id} value={site.id}>{site.id} · {site.name}</option>)}</select></label>)}</div>
        <div className="form-grid"><label className="field"><span>Capacity (Gbps)</span><input name="capacity" type="number" required min="0.001" step="any" defaultValue={400}/></label><label className="field"><span>Routing cost</span><input name="cost" type="number" required min="0.001" step="any" defaultValue={10}/></label></div>
        <div className="form-grid"><label className="field"><span>Link type</span><select name="kind">{['terrestrial', 'subsea', 'peering'].map(kind => <option key={kind} value={kind}>{title(kind)}</option>)}</select></label><label className="field"><span>One-way latency (ms)</span><input name="latency" type="number" required min="0" step="any" defaultValue={10}/></label></div>
        <p className="form-note">The initial latency is a 10 ms planning assumption. Enter a one-way estimate for the actual route.</p>
        <label className="field"><span>Fiber groups (optional)</span><input name="srlgs" placeholder="e.g. PAC-2" list="known-fiber-groups"/><small>Separate shared-risk group IDs with commas. Each selected group can fail both directions together.</small></label>
        <datalist id="known-fiber-groups">{topology.srlgs.map(group => <option key={group.id} value={group.id}/>)}</datalist>
        <label className="checkbox-label"><input name="reverse" type="checkbox" defaultChecked/> Add a reverse direction on the same physical circuit</label>
      </>}
      {tab === 'site' && <>
        <div className="form-grid"><label className="field"><span>Site ID</span><input name="id" required maxLength={32} placeholder="DUB2"/></label><label className="field"><span>Site name</span><input name="name" required placeholder="Dublin West"/></label></div>
        <div className="form-grid"><label className="field"><span>Region</span><select name="region">{['US', 'EU', 'APAC'].map(region => <option key={region}>{region}</option>)}</select></label><label className="field"><span>Role</span><select name="role">{['core', 'aggregation', 'edge'].map(role => <option key={role} value={role}>{title(role)}</option>)}</select></label></div>
        <div className="form-grid"><label className="field"><span>Latitude</span><input name="latitude" type="number" required min="-90" max="90" step="any"/></label><label className="field"><span>Longitude</span><input name="longitude" type="number" required min="-180" max="180" step="any"/></label></div>
        <label className="field"><span>Time zone (IANA)</span><input name="timezone" required defaultValue="UTC" placeholder="Europe/Dublin"/></label>
      </>}
      {invalid && <p className="error" role="alert">{invalid}</p>}
      <div className="dialog-actions"><button className="button secondary" type="button" onClick={onClose} disabled={submitting}>Cancel</button><button className="button primary" type="submit" disabled={submitting || (tab === 'edit' && !link)}>{submitting ? <LoaderCircle className="spin" size={16}/> : tab === 'edit' ? <PencilLine size={15}/> : <Plus size={17}/>} {tab === 'edit' ? 'Save link edit' : tab === 'link' ? 'Save new link' : 'Save new site'}</button></div>
    </form>
  </Dialog>;
}
