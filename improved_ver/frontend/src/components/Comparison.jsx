import { useEffect, useState } from 'react'
import { ArrowRight, CheckCircle2, GitCompare, LoaderCircle, SearchX, XCircle, ArrowUpRight, AlertCircle } from 'lucide-react'

// "Broken" here means Broken or Inaccessible (the same rule the API uses). 403/429 ("Unknown") are never counted.
const groups = [
  { key: 'newly_broken', label: 'Newly broken', note: 'Working before, failing now', icon: XCircle, tone: 'broken' },
  { key: 'fixed', label: 'Fixed', note: 'Failed before, fine now', icon: CheckCircle2, tone: 'working' },
  { key: 'still_broken', label: 'Still broken', note: 'Failing in both scans', icon: AlertCircle, tone: 'inaccessible' },
  { key: 'new_redirects', label: 'New redirects', note: 'Did not redirect before', icon: ArrowUpRight, tone: 'redirected' },
  { key: 'no_longer_found', label: 'No longer found', note: 'Was broken, now not on the site', icon: SearchX, tone: 'unknown' },
]

function describe(item) {
  if (item.classification === null) return `${item.previous_classification} in the earlier scan, not found now`
  const now = item.http_status ? `${item.classification} (${item.http_status})` : item.classification
  return item.previous_classification ? `${item.previous_classification} → ${now}` : `New in this scan: ${now}`
}

export default function Comparison({ scan, history, request }) {
  const [baseline, setBaseline] = useState('')   // '' = the most recent earlier scan of this URL
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [open, setOpen] = useState(null)

  const earlier = history.filter(item => item.submitted_url === scan.submitted_url && item.scan_id < scan.scan_id)

  useEffect(() => { setBaseline('') }, [scan.scan_id])
  useEffect(() => {
    let cancelled = false
    setLoading(true); setError('')
    request(`/api/scans/${scan.scan_id}/compare${baseline ? `?previous_id=${baseline}` : ''}`)
      .then(result => { if (!cancelled) { setData(result); setOpen(groups.find(g => result[g.key]?.length)?.key || 'newly_broken') } })
      .catch(err => { if (!cancelled) { setData(null); setError(err.message) } })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [scan.scan_id, baseline])

  const heading = <div className="results-header"><div><div className="results-title-row"><h2>Changes since the last scan</h2></div><p>What got worse, what was fixed and what still needs attention.</p></div>
    {earlier.length > 1 && <label className="select-wrap compare-select"><select aria-label="Scan to compare with" value={baseline} onChange={e => setBaseline(e.target.value)}><option value="">Latest earlier scan</option>{earlier.map(item => <option key={item.scan_id} value={item.scan_id}>{new Date(item.scan_date).toLocaleString()}</option>)}</select></label>}</div>

  if (loading && !data) return <section className="results-card compare-card">{heading}<div className="compare-message"><LoaderCircle size={16} className="spin" />Comparing scans…</div></section>
  if (error) return <section className="results-card compare-card">{heading}<div className="compare-message"><AlertCircle size={16} />{error}</div></section>
  if (!data) return null
  if (!data.previous_scan_id) return <section className="results-card compare-card">{heading}<div className="compare-message"><GitCompare size={16} />This is the first saved scan of this URL. Scan it again later to see what changed.</div></section>

  const items = data[open] || []
  return <section className="results-card compare-card">{heading}
    <div className="compare-meta"><span>Compared with scan from <b>{new Date(data.previous_date).toLocaleString()}</b></span><ArrowRight size={12} /><span>This scan <b>{new Date(data.current_date).toLocaleString()}</b></span></div>
    {data.warning && <div className="compare-warning"><AlertCircle size={14} />{data.warning}</div>}
    <div className="compare-grid">{groups.map(({ key, label, note, icon: Icon, tone }) => <button key={key} className={`compare-tile ${open === key ? 'active' : ''}`} onClick={() => setOpen(key)} aria-pressed={open === key}>
      <span className={`stat-icon ${tone}`}><Icon size={16} /></span><span className="stat-label">{label}</span><strong className="compare-count">{data[key].length}</strong><span className="stat-note">{note}</span></button>)}</div>
    {items.length ? <ul className="compare-list">{items.map(item => <li key={`${item.resource_type}-${item.url}`}>
      <div className="compare-line"><span className={`res-chip ${item.resource_type.toLowerCase()}`}>{item.resource_type}</span><a className="mono" href={item.url} target="_blank" rel="noreferrer" title={item.url}>{item.url}</a></div>
      <div className="compare-detail"><span>{describe(item)}</span>{item.source_page && <span title={item.source_page}>on {item.source_page}</span>}{item.error_message && <span className="row-error">{item.error_message}</span>}</div></li>)}</ul>
      : <div className="compare-empty">Nothing in this group.</div>}
  </section>
}
