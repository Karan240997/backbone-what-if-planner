import type { LaunchEpisode, Run } from './api';
import { gbps, number, percent, title } from './format';

const timestamp = (value: string) => new Date(value).toLocaleString('en-US', { timeZone: 'UTC', dateStyle: 'medium', timeStyle: 'short' });

function Episode({ episode, run, selectLink }: { episode: LaunchEpisode; run: Run; selectLink: (id: string) => void }) {
  const label = (id?: string | null) => run.failures.find(item => item.id === id)?.label ?? id ?? '—';
  return <section className="launch-episode">
    <div className="panel-header"><div><h3>{episode.label}</h3><p>{timestamp(episode.start_at)} to {timestamp(episode.end_at)} UTC · {number(episode.duration_hours)} hours · {number(episode.multiplier)}× {title(episode.service)} demand</p></div><span className={`decision ${episode.fits ? 'fits' : 'blocked'}`}>{episode.fits ? 'Launch fits' : 'Launch needs mitigation'}</span></div>
    <div className="guide-evidence-body"><p><strong>Capacity</strong> {episode.capacity_fits ? 'Within limits' : `${number(episode.overloaded_links)} directed links breach their planning limit`} · <strong>Reachability</strong> {episode.reachability_fits ? 'No additional stranded demand' : `${gbps(episode.stranded_gbps)} stranded (${gbps(episode.additional_stranded_gbps)} more than without launch traffic)`}</p><p>Peak additional demand {gbps(episode.peak_added_gbps)} · Driving case {label(episode.worst_failure_id)}.</p><p>Use the episode window for rollout decisions and the monthly plan for sustained growth.</p></div>
    {episode.links.length ? <div className="table-wrap"><table><thead><tr><th>Directed link</th><th className="num">Peak load</th><th className="num">Peak utilization</th><th className="num">Sizing-case limit</th><th className="num">Extra risk</th><th>Driving case</th><th className="num">Add capacity</th><th>Order by</th></tr></thead><tbody>{episode.links.map(link => <tr key={link.link_id}>
      <td><button className="link-cell" type="button" onClick={() => selectLink(link.link_id)}>{link.link_id}</button></td><td className="num">{gbps(link.peak_load_gbps)}</td><td className="num">{percent(link.peak_utilization)}</td><td className="num">{percent(link.utilization_limit)}</td><td className="num">{gbps(link.additional_risk_gbps)}</td><td>{label(link.driving_failure_id)}</td><td className="num">{gbps(link.add_gbps)}</td><td>{link.order_by ?? '—'}</td>
    </tr>)}</tbody></table></div> : <p className="empty-state">No link needs extra capacity for this episode.</p>}
  </section>;
}

export function LaunchReport({ run, selectLink }: { run: Run; selectLink: (id: string) => void }) {
  return <>{run.episodes?.map(episode => <Episode key={episode.id} episode={episode} run={run} selectLink={selectLink}/>)}</>;
}
