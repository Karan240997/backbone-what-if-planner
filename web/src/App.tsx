import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Activity, ArrowUpRight, ChartNoAxesCombined, ChevronRight, CircleDot, Database, FlaskConical, GitBranch, Gauge, Lightbulb, Link2, Menu, Network, Route, Send, X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { api } from './api';
import type { Edits, Options, Run, Scenario } from './api';
import { CalibrationExplorer, ErrorMessage, ForecastExplorer, Loading, TelemetryExplorer } from './Analytics';
import { Benchmarks } from './Benchmarks';
import { defaultOptions, ScenarioControls, TopologyEditor } from './Controls';
import { NetworkMap } from './NetworkMap';
import { RequestMode } from './RequestMode';
import { Results, RunMetrics } from './Results';
import { Guides, GuideEvidence, parseGuide, preparedGuides } from './Guides';
import type { GuideId } from './Guides';
import { Evidence } from './Evidence';
import { useRunJob } from './RunJob';
import './styles.css';

const views = [
  { id: 'workspace', label: 'Scenario workspace', group: 'Planning', icon: Network },
  { id: 'request', label: 'Request mode', group: 'Planning', icon: Send },
  { id: 'guides', label: 'Scenario examples', group: 'Planning', icon: Lightbulb },
  { id: 'forecasts', label: 'Forecast explorer', group: 'Analysis', icon: ChartNoAxesCombined },
  { id: 'telemetry', label: 'Telemetry', group: 'Analysis', icon: Activity },
  { id: 'calibration', label: 'Calibration', group: 'Analysis', icon: FlaskConical },
  { id: 'benchmarks', label: 'Benchmarks', group: 'Analysis', icon: Gauge },
  { id: 'evidence', label: 'Public data evidence', group: 'Analysis', icon: Database },
] as const;
type View = typeof views[number]['id'];
interface Location { view: View; scenario: string | null; run: string | null; against: string | null; guide: GuideId | null; }
function readLocation(): Location {
  const keys = new URLSearchParams(window.location.search);
  return { view: views.find(view => view.id === keys.get('view'))?.id ?? 'workspace', scenario: keys.get('scenario'), run: keys.get('run'), against: keys.get('against'), guide: parseGuide(keys.get('guide')) };
}

function locationUrl(location: Location) {
  const url = new URL(window.location.href);
  url.search = '';
  if (location.view !== 'workspace') url.searchParams.set('view', location.view);
  if (location.scenario) url.searchParams.set('scenario', location.scenario);
  if (location.run) url.searchParams.set('run', location.run);
  if (location.against) url.searchParams.set('against', location.against);
  if (location.guide) url.searchParams.set('guide', location.guide);
  return url;
}

// Failure sets and overrides can arrive in a different order on imported runs. Sort them before comparing inputs.
function runOptions(run: Run): Options {
  return {
    growth_case: run.growth_case,
    start_month: run.start_month,
    horizon_months: run.horizon_months,
    failure_sets: [...run.failure_sets].sort(),
    service_growth: Object.fromEntries(Object.entries(run.inputs?.service_growth ?? run.service_growth ?? {}).sort(([left], [right]) => left.localeCompare(right))),
  };
}

function matchingOptions(a: Run, b: Run) {
  const sameModels = ['demand_snapshot', 'forecast_version', 'engine_version'].every(key => a.provenance[key] === b.provenance[key]);
  return sameModels && JSON.stringify(runOptions(a)) === JSON.stringify(runOptions(b));
}

export default function App() {
  const [location, setLocation] = useState<Location>(readLocation);
  const locationRef = useRef(location);
  const [menuOpen, setMenuOpen] = useState(false);
  const [options, setOptions] = useState<Options>(() => location.guide ? preparedGuides[location.guide]?.options ?? defaultOptions : defaultOptions);
  const [selectedId, setSelectedId] = useState<string | null>(() => location.guide ? preparedGuides[location.guide]?.linkId ?? null : null);
  const [editOpen, setEditOpen] = useState(false);
  const [working, setWorking] = useState(false);
  const [actionError, setActionError] = useState<unknown>(null);
  const [status, setStatus] = useState('');
  const query = useQueryClient();
  const top = useRef<HTMLDivElement>(null);
  const menuButton = useRef<HTMLButtonElement>(null);
  const closeMenuButton = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!menuOpen) return;
    closeMenuButton.current?.focus();
    function escape(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        setMenuOpen(false);
        menuButton.current?.focus();
      }
    }
    window.addEventListener('keydown', escape);
    return () => window.removeEventListener('keydown', escape);
  }, [menuOpen]);

  function closeNavigation() {
    setMenuOpen(false);
    menuButton.current?.focus();
  }
  const scenarioRef = useRef<Promise<Scenario> | null>(null);

  // A job can finish during navigation. Read the current destination from the ref inside completion callbacks.
  function navigate(next: Partial<Location>, replace = false) {
    const destination = { ...locationRef.current, ...next };
    window.history[replace ? 'replaceState' : 'pushState'](null, '', locationUrl(destination));
    locationRef.current = destination;
    setLocation(destination);
  }

  useEffect(() => {
    const change = () => {
      const next = readLocation();
      const previous = locationRef.current;
      if (!next.run && (next.scenario !== previous.scenario || next.guide !== previous.guide)) {
        const preset = next.guide ? preparedGuides[next.guide] : undefined;
        setOptions(preset?.options ?? defaultOptions);
        setSelectedId(preset?.linkId ?? null);
      }
      locationRef.current = next;
      setLocation(next);
    };
    window.addEventListener('popstate', change);
    return () => window.removeEventListener('popstate', change);
  }, []);

  const onWorkspace = location.view === 'workspace';
  const config = useQuery({ queryKey: ['config'], queryFn: api.config });
  const baseTopology = useQuery({ queryKey: ['topology', 'baseline'], queryFn: api.baselineTopology });
  const baseline = useQuery({ queryKey: ['baseline', 'default'], queryFn: () => api.baselineRun(), enabled: onWorkspace });
  const scenarioQuery = useQuery({ queryKey: ['scenario', location.scenario], queryFn: () => api.scenario(location.scenario!), enabled: Boolean(location.scenario) });
  const branch = useQuery({ queryKey: ['topology', location.scenario], queryFn: () => api.topology(location.scenario!), enabled: Boolean(location.scenario) });
  const scenarioRun = useQuery({ queryKey: ['run', location.run], queryFn: () => api.run(location.run!), enabled: Boolean(location.run) && onWorkspace });
  const active = scenarioRun.data;
  const historicalTopology = useQuery({ queryKey: ['run-topology', active?.id], queryFn: () => api.runTopology(active!.id), enabled: Boolean(active) && onWorkspace });
  const baseRun = baseline.data;
  const defaultMatched = Boolean(active && baseRun && matchingOptions(active, baseRun));
  const activeOptions = active && runOptions(active);
  const isDemandRun = Boolean(active?.inputs?.additional_demand);
  const matchingBase = useQuery({ queryKey: ['baseline', activeOptions], queryFn: () => api.baselineRun(activeOptions), enabled: Boolean(active && baseRun && !defaultMatched && !location.against && !isDemandRun) && onWorkspace });
  const requestedReference = useQuery({ queryKey: ['run', location.against], queryFn: () => api.run(location.against!), enabled: Boolean(active && location.against && onWorkspace) });
  const comparator = location.against ? requestedReference.data : defaultMatched ? baseRun : matchingBase.data;
  const match = Boolean(active && comparator && matchingOptions(active, comparator));
  // A service request needs its pre-request topology. Comparing it with the unedited network can mix two changes.
  const referenceValid = Boolean(match && !comparator?.inputs?.additional_demand && (!isDemandRun || (location.against && active?.provenance.topology_version === comparator?.provenance.topology_version)));
  const againstId = referenceValid ? comparator?.id : undefined;
  const mismatch = Boolean(active && comparator && !referenceValid);
  const diff = useQuery({ queryKey: ['diff', active?.id, againstId], queryFn: () => api.diff(active!.id, againstId!), enabled: Boolean(active && againstId) && onWorkspace });
  const shownRun = active ?? (location.guide && preparedGuides[location.guide] ? undefined : baseRun);
  const topology = location.scenario ? branch.data : baseTopology.data;
  // Results use the frozen run topology. The editor opens the current branch even when viewing an older run.
  const mapTopology = active ? historicalTopology.data : topology;
  const scenario = scenarioQuery.data;
  const selected = topology?.links.find(link => link.id === selectedId);
  const plans = shownRun?.links ?? [];
  const stale = Boolean(scenario && !active && (scenario.edits?.links?.length || scenario.edits?.add_links?.length || scenario.edits?.add_sites?.length));
  const activeLocation = views.find(view => view.id === location.view)!;
  const guide = location.guide ? preparedGuides[location.guide] : undefined;
  const queue = useRunJob(completeRun, setActionError);
  const busy = working || Boolean(queue.id);

  useEffect(() => {
    if (!active) return;
    setOptions(runOptions(active));
    if (active.scenario_id !== 'baseline' && active.scenario_id !== locationRef.current.scenario) {
      navigate({ scenario: active.scenario_id }, true);
    }
  }, [active]);

  useEffect(() => {
    if (!status) return;
    const timer = window.setTimeout(() => setStatus(''), 5000);
    return () => window.clearTimeout(timer);
  }, [status]);

  async function ensureScenario() {
    if (locationRef.current.scenario) {
      return query.fetchQuery({ queryKey: ['scenario', locationRef.current.scenario], queryFn: () => api.scenario(locationRef.current.scenario!) });
    }
    if (!scenarioRef.current) {
      scenarioRef.current = api.createScenario('What-if scenario').then(result => {
        query.setQueryData(['scenario', result.id], result);
        if (baseTopology.data) query.setQueryData(['topology', result.id], baseTopology.data);
        navigate({ scenario: result.id }, true);
        return result;
      }).finally(() => { scenarioRef.current = null; });
    }
    return scenarioRef.current;
  }

  async function saveEdits(edits: Edits) {
    const current = await ensureScenario();
    const saved = await api.editScenario(current.id, edits);
    query.setQueryData(['scenario', current.id], saved);
    const updated = await api.topology(current.id);
    query.setQueryData(['topology', current.id], updated);
    // Leave the previous run available by ID and return the active view to the edited branch.
    navigate({ scenario: current.id, run: null, against: null }, true);
    const id = edits.links?.[0]?.id ?? edits.add_links?.[0]?.id;
    if (id) setSelectedId(id);
    setStatus('Topology edit saved.');
    return true;
  }

  function completeRun(run: Run) {
    query.setQueryData(['run', run.id], run);
    if (locationRef.current.scenario === run.scenario_id) {
      navigate({ run: run.id, against: null }, true);
    }
    setStatus('Simulation completed.');
  }

  async function prepareGuide(id: GuideId) {
    setActionError(null);
    if (id === 'streaming-launch') {
      navigate({ view: 'request', guide: id, scenario: null, run: null, against: null });
      top.current?.scrollIntoView({ block: 'start' });
      return;
    }
    const template = preparedGuides[id];
    if (!template) return;
    setWorking(true);
    try {
      let made = await api.createScenario(template.title);
      if (template.edits) made = await api.editScenario(made.id, template.edits);
      query.setQueryData(['scenario', made.id], made);
      if (template.edits) query.setQueryData(['topology', made.id], await api.topology(made.id));
      else if (baseTopology.data) query.setQueryData(['topology', made.id], baseTopology.data);
      setOptions(template.options);
      setSelectedId(template.linkId ?? null);
      navigate({ view: 'workspace', guide: id, scenario: made.id, run: null, against: null });
      requestAnimationFrame(() => document.getElementById('guide-heading')?.focus());
      top.current?.scrollIntoView({ block: 'start' });
    } catch (error) { setActionError(error); }
    finally { setWorking(false); }
  }

  async function runScenario() {
    setActionError(null);
    setWorking(true);
    try {
      const current = await ensureScenario();
      if (config.data?.background_jobs) queue.attach(await api.queueRun(current.id, options));
      else completeRun(await api.startRun(current.id, options));
    } catch (error) { setActionError(error); }
    finally { setWorking(false); }
  }

  function inspectRequest(run: Run, comparison: string) {
    query.setQueryData(['run', run.id], run);
    navigate({ view: 'workspace', scenario: run.scenario_id, run: run.id, against: comparison });
    top.current?.scrollIntoView({ block: 'start' });
  }

  function selectLink(id: string) {
    setSelectedId(id);
  }

  function selectResultLink(id: string) {
    selectLink(id);
    document.getElementById('map-heading')?.scrollIntoView({ block: 'center', behavior: 'smooth' });
  }

  async function copyLink() {
    try { await navigator.clipboard.writeText(locationUrl(locationRef.current).href); setStatus('Link copied.'); }
    catch { setStatus('Copy the address from your browser to share this view.'); }
  }

  const errors = [actionError, config.error, historicalTopology.error, location.scenario ? branch.error : baseTopology.error, scenarioQuery.error, scenarioRun.error, baseline.error, matchingBase.error, requestedReference.error, diff.error].filter(Boolean);

  return <div className="app-shell">
    <a href="#main-content" className="skip-link">Skip to workspace</a>
    {menuOpen && <button className="nav-shade" type="button" onClick={closeNavigation} tabIndex={-1} aria-label="Dismiss navigation"/>}
    <aside id="site-navigation" className={`sidebar ${menuOpen ? 'show-nav' : ''}`}>
      {menuOpen && <button ref={closeMenuButton} className="icon-button drawer-close" type="button" onClick={closeNavigation} aria-label="Close navigation"><X size={20}/></button>}
      <a href={locationUrl({ view: 'workspace', scenario: null, run: null, against: null, guide: null }).href} className="brand" onClick={event => { event.preventDefault(); setMenuOpen(false); navigate({view:'workspace',scenario:null,run:null,against:null,guide:null}); setOptions(defaultOptions); setSelectedId(null); }}>
        <span className="brand-mark"><Network size={23} strokeWidth={1.9}/></span><div>Backbone<span>Capacity planner</span></div>
      </a>
      <nav aria-label="Main navigation">{['Planning', 'Analysis'].map(group => <div key={group} className="nav-group">
        <p>{group}</p>{views.filter(view => view.group === group).map(({ id, label, icon: Icon }) => <a key={id} href={locationUrl({ ...location, view: id }).href} aria-current={location.view === id ? 'page' : undefined} onClick={event => {
          if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
          event.preventDefault(); setMenuOpen(false); navigate(id === 'request' ? { view: id, guide: null } : { view: id }); top.current?.scrollIntoView({ block: 'start' });
        }}><Icon size={18} strokeWidth={1.7}/>{label}{location.view === id && <ChevronRight size={14} className="nav-active-arrow"/>}</a>)}
      </div>)}</nav>
      <div className="sidebar-foot"><span className="sidebar-dot"/> Synthetic planning network</div>
    </aside>
    <div className="app-content" ref={top}>
      <header className="topbar">
        <div className="breadcrumbs"><button ref={menuButton} className="icon-button drawer-button" type="button" onClick={() => setMenuOpen(true)} aria-label="Open navigation" aria-expanded={menuOpen} aria-controls="site-navigation"><Menu size={20}/></button><span>Backbone planner</span><ChevronRight size={13}/><strong>{activeLocation.label}</strong></div>
        <div className="top-actions">{onWorkspace && location.scenario && <button className="button ghost compact" type="button" disabled={busy} onClick={() => { navigate({scenario:null,run:null,against:null,guide:null}); setOptions(defaultOptions); setSelectedId(null); setActionError(null); }}><GitBranch size={15}/> Open baseline</button>}<button type="button" onClick={copyLink} className="button secondary compact" aria-label="Copy link to this view"><Link2 size={15}/> <span>Copy link</span></button></div>
      </header>
      <main id="main-content" className="main-content">
        {onWorkspace && <>
          <div className="page-heading"><div><h1>Backbone What-If Planner</h1><p>Test demand growth and network failures before committing to capacity upgrades.</p></div><span className={`badge ${active ? 'branch-badge' : ''}`}>{active ? <GitBranch size={15}/> : <CircleDot size={14}/>} {active ? 'Scenario results' : 'Baseline results'}</span></div>
          {errors.length > 0 && <ErrorMessage error={errors[0]}/>}
          {guide && location.guide && <GuideEvidence id={location.guide} run={active}/>}
          <RunMetrics run={shownRun} diff={diff.data}/>
          <div className="workspace-grid">
            {mapTopology ? <NetworkMap key={location.guide ?? 'default'} initialFailure={guide?.failure} initialEpisode={location.guide === 'temporary-launch' ? 'software-launch' : undefined} thresholds={config.data?.policy?.util_limit} topology={mapTopology} plans={stale ? [] : plans} run={stale ? undefined : shownRun} selected={selectedId} selectLink={selectLink} failuresIncluded={Boolean(shownRun?.failure_sets.length)}/> : <Loading text="Loading the backbone topology…"/>}
            <ScenarioControls config={config.data} options={options} setOptions={setOptions} scenario={scenario} selected={selected} onEdit={() => setEditOpen(true)} onRun={runScenario} busy={busy} disabled={!topology || !config.data} stale={stale} job={queue.job} jobError={queue.error} recoverJob={queue.recover}/>
          </div>
          {active && againstId && <div className="compare-banner"><Route size={17}/><div><strong>{isDemandRun ? 'Resimulated demand request' : location.against ? 'Selected comparison run' : 'Matched baseline comparison'}</strong><p>{isDemandRun ? 'Changes are measured against the same topology before adding the request.' : 'Both runs use the same growth preset, service overrides, start month, horizon and failure sets.'}</p></div><button className="link-cell" type="button" onClick={() => document.getElementById('results-heading')?.scrollIntoView({ behavior: 'smooth' })}>View results <ArrowUpRight size={14}/></button></div>}
          <Results run={shownRun} unavailableComparison={mismatch ? "The reference run uses different simulation inputs." : isDemandRun && !location.against ? "This link does not include the saved pre-request run." : undefined} config={config.data} scenarioName={active ? scenario?.name : undefined} diff={diff.data} links={mapTopology?.links ?? []} scenario={Boolean(active)} selectLink={selectResultLink} onEdit={() => document.getElementById('scenario-controls')?.scrollIntoView({ behavior: 'smooth' })}/>
          {editOpen && topology && <TopologyEditor topology={topology} selected={selected} onClose={() => setEditOpen(false)} onSave={saveEdits}/>}
        </>}
        {location.view === 'request' && (errors.length ? <ErrorMessage error={errors[0]}/> : !topology || !config.data ? <Loading text="Loading request options…"/> : <RequestMode key={location.guide ?? 'request'} isLaunch={location.guide === 'streaming-launch'} config={config.data} topology={topology} scenario={scenario} ensureScenario={ensureScenario} inspectRun={inspectRequest}/>)}
        {location.view === 'guides' && <>{actionError != null && <ErrorMessage error={actionError}/>}<Guides prepare={prepareGuide} disabled={busy || !config.data}/></>}
        {location.view === 'evidence' && <Evidence/>}
        {location.view === 'forecasts' && <ForecastExplorer config={config.data} topology={baseTopology.data}/>}
        {location.view === 'telemetry' && <TelemetryExplorer/>}
        {location.view === 'calibration' && <CalibrationExplorer/>}
        {location.view === 'benchmarks' && <Benchmarks/>}
      </main>
      <footer className="app-footer"><span>Backbone What-If Planner</span><span>Directed topology · Gbps · UTC dates</span></footer>
    </div>
    {status && <div className="toast" role="status">{status}</div>}
  </div>;
}
