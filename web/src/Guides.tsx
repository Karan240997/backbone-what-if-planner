import { ArrowRight, Cable, ChartNoAxesCombined, GitCompareArrows, Unplug } from 'lucide-react';
import type { Edits, Options, Run } from './api';
import { date, gbps, number, percent } from './format';

export type GuideId = 'streaming-launch' | 'temporary-launch' | 'cable-outage' | 'stranded-vs-overloaded' | 'routing-option' | 'upgrade-option';

export interface PreparedGuide {
  title: string;
  options: Options;
  edits?: Edits;
  linkId?: string;
  failure?: string;
}

const cableOptions: Options = { growth_case: 'expected', failure_sets: ['trans-pacific-single'], horizon_months: 36 };
const comparisonOptions: Options = { growth_case: 'expected', failure_sets: ['n1-links', 'fiber-cuts'], horizon_months: 36 };
const comparisonLink = 'PAC-SJC-ICN-F';

export const preparedGuides: Partial<Record<GuideId, PreparedGuide>> = {
  'temporary-launch': { title: 'Software update launch spike', options: { growth_case: 'launch-spike', failure_sets: ['n1-links', 'fiber-cuts'], horizon_months: 36 } },
  'cable-outage': { title: 'Pacific cable outage', options: cableOptions, failure: 'trans-pacific-single', linkId: comparisonLink },
  'stranded-vs-overloaded': { title: 'Overload and reachability', options: { growth_case: 'high', failure_sets: ['trans-pacific-single', 'n1-sites'], horizon_months: 36 }, failure: 'trans-pacific-single', linkId: comparisonLink },
  'routing-option': { title: 'Routing cost option', options: comparisonOptions, edits: { links: [{ id: comparisonLink, cost: 22 }] }, linkId: comparisonLink },
  'upgrade-option': { title: 'Capacity upgrade option', options: comparisonOptions, edits: { links: [{ id: comparisonLink, capacity_gbps: 800 }, { id: 'PAC-SJC-ICN-R', capacity_gbps: 800 }] }, linkId: comparisonLink },
};

export function parseGuide(value: string | null): GuideId | null {
  return value === 'streaming-launch' || (value !== null && Object.hasOwn(preparedGuides, value)) ? value as GuideId : null;
}

export const launchRequest = {
  source: 'SEA', target: 'NRT', service: 'media-streaming', extra_gbps: 400,
  options: cableOptions,
};

const examples = [
  {
    icon: ChartNoAxesCombined, name: 'Streaming launch',
    question: 'Can we carry an extra 400 Gbps from Seattle to Tokyo?',
    assumptions: 'Media streaming grows by 400 Gbps from July 2027. PAC-1 is the required cable-loss test.',
    decision: 'Use the request verdict, then check whether additional demand changes any order-by date or strands traffic.',
    actions: [{ id: 'streaming-launch', label: 'Load streaming request' }],
  },
  {
    icon: ChartNoAxesCombined, name: '48-hour software update launch',
    question: 'Can the network absorb a temporary campaign spike?',
    assumptions: 'Multiply software-update demand by four, January 15–17, 2027 at 09:00 UTC. Test single-circuit and shared-fiber failures.',
    decision: 'Use the launch-window verdict to plan staged rollout or temporary capacity. Use the separate monthly plan for durable growth.',
    actions: [{ id: 'temporary-launch', label: 'Load 48-hour launch test' }],
  },
  {
    icon: Cable, name: 'Pacific cable outage',
    question: 'What happens when the Seattle–Tokyo cable is unavailable?',
    assumptions: 'Expected demand growth over three years. The PAC-1 outage removes both circuit directions.',
    decision: 'Inspect the case snapshot, then compare surviving SJC → ICN load and the proposed capacity with its 90% failure limit.',
    actions: [{ id: 'cable-outage', label: 'Load cable outage' }],
  },
  {
    icon: Unplug, name: 'Overload and reachability',
    question: 'Will another circuit fix the risk, or do we need another path?',
    assumptions: 'High demand growth. Test the single PAC-1 cable loss and each single-site outage separately.',
    decision: 'Review overloaded links for possible capacity additions. Review stranded pairs for an independent path or a more resilient service endpoint.',
    actions: [{ id: 'stranded-vs-overloaded', label: 'Load capacity and reachability test' }],
  },
  {
    icon: GitCompareArrows, name: 'Routing cost or capacity',
    question: 'Can we move the load before buying more capacity?',
    assumptions: 'Compare a forward routing-cost edit with 800 Gbps each way on the San Jose–Seoul circuit under the same three-year failure study.',
    decision: 'Compare each branch against the original topology. Inspect other links too because a routing weight change can shift the risk elsewhere.',
    actions: [{ id: 'routing-option', label: 'Test routing cost 34 → 22' }, { id: 'upgrade-option', label: 'Test capacity 400 → 800 Gbps' }],
  },
] as const;

export function Guides({ prepare, disabled }: { prepare: (id: GuideId) => void; disabled: boolean }) {
  return <>
    <div className="page-heading"><div><h1>Scenario examples</h1><p>Reproduce common backbone planning decisions on a fresh branch of the 12-site Pacific study.</p></div></div>
    <div className="guide-grid">{examples.map(({ icon: Icon, name, question, assumptions, decision, actions }) => <section key={name} className="panel guide-panel">
      <div className="panel-header"><span className="metric-icon teal"><Icon size={19}/></span><div><h2>{name}</h2><p>{question}</p></div></div>
      <dl className="detail-list guide-details"><div><dt>Assumptions</dt><dd>{assumptions}</dd></div><div><dt>Decision</dt><dd>{decision}</dd></div></dl>
      <div className="guide-actions">{actions.map(action => <button key={action.id} className="button secondary" type="button" onClick={() => prepare(action.id)} disabled={disabled}>{action.label}<ArrowRight size={15}/></button>)}</div>
    </section>)}</div>
  </>;
}

export function GuideEvidence({ id, run }: { id: GuideId; run?: Run }) {
  const example = examples.find(item => item.actions.some(action => action.id === id));
  if (!example) return null;
  const failure = run?.failures.find(item => item.id === run.summary.driving_failure_id);
  const phase = run ? 'Decision evidence' : 'Run setup';
  const focused = run?.links.find(link => link.link_id === preparedGuides[id]?.linkId);
  const launch = run?.episodes?.[0];
  const facts = !run ? null : launch
    ? `${launch.fits ? 'The launch fits' : 'Stage the launch or mitigate the bottleneck'} under this model. The ${number(launch.multiplier)}× episode adds up to ${gbps(launch.peak_added_gbps)} on the modeled network. See Launch episodes for case-level evidence.`
    : id === 'stranded-vs-overloaded'
    ? `${number(run.summary.overloaded_links)} directed links breach their planning limit. The worst case strands ${gbps(run.summary.stranded_gbps)}${failure ? ` in ${failure.label}` : ''}. Check Demand impact for the affected pairs.`
    : focused
      ? `SJC → ICN peaks at ${percent(focused.peak_utilization)} against its ${gbps(focused.capacity_gbps)} capacity. ${focused.add_gbps > 0 ? `Recommended addition of ${gbps(focused.add_gbps)}. Order by ${date(focused.order_by)}.` : 'The selected link stays within its planning limits for this run.'} ${number(run.summary.overloaded_links)} directed links breach their limits across the network.`
      : `${number(run.summary.overloaded_links)} directed links breach their planning limits across this run.`;
  return <section className="panel guide-evidence" aria-labelledby="guide-heading">
    <div className="panel-header"><div><h2 id="guide-heading" tabIndex={-1}>{example.name}</h2><p>{example.question}</p></div><span className="badge">{phase}</span></div>
    <div className="guide-evidence-body"><p><strong>Preset assumptions</strong> {example.assumptions}</p><p><strong>Decision</strong> {example.decision}</p>{facts ? <p><strong>Evidence</strong> {facts}</p> : <p>Run the prepared scenario to see the simulated outputs.</p>}</div>
  </section>;
}
