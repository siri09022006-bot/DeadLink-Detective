import { useEffect, useMemo, useState } from 'react'
import { Activity, AlertCircle, ArrowDown, ArrowDownRight, ArrowLeft, ArrowRight, ArrowUpRight, Check, CheckCircle2, ChevronDown, CircleHelp, Clock3, ExternalLink, FileDown, Filter, Globe2, History, Link2, LoaderCircle, Search, ShieldCheck, Trash2, X, XCircle } from 'lucide-react'

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000'
const filters = ['All links', 'Broken', 'Inaccessible', 'Redirected', 'Unknown', 'Working']
const styles = {
  Working: { icon: CheckCircle2, cls: 'working', label: 'Working' },
  Broken: { icon: XCircle, cls: 'broken', label: 'Broken' },
  Inaccessible: { icon: CircleHelp, cls: 'inaccessible', label: 'Inaccessible' },
  Redirected: { icon: ArrowUpRight, cls: 'redirected', label: 'Redirected' },
  Unknown: { icon: CircleHelp, cls: 'unknown', label: 'Unknown' },
}

async function request(path, options) {
  const response = await fetch(`${API}${path}`, options)
  if (!response.ok) {
    let message = `Request failed (${response.status})`
    try { message = (await response.json()).detail || message } catch { /* keep fallback */ }
    throw new Error(message)
  }
  return response.status === 204 ? null : response.json()
}

function Brand() {
  return <div className="brand"><div className="brand-mark"><ShieldCheck size={22} strokeWidth={2.1} /></div><div><div className="brand-name">DeadLink <span>Detective</span></div><div className="brand-caption">WEBSITE HEALTH MONITOR</div></div></div>
}

function StatusBadge({ value }) {
  const item = styles[value] || styles.Unknown
  const Icon = item.icon
  return <span className={`status-badge ${item.cls}`}><Icon size={14} strokeWidth={2.1} />{item.label}</span>
}

function Empty({ icon: Icon = Link2, title, detail }) {
  return <div className="empty-state"><div className="empty-icon"><Icon size={22} /></div><strong>{title}</strong><span>{detail}</span></div>
}

export default function App() {
  const [page, setPage] = useState('scan')
  const [scan, setScan] = useState(null)
  const [history, setHistory] = useState([])
  const [url, setUrl] = useState('')
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('All links')
  const [kind, setKind] = useState('All types')
  const [httpFilter, setHttpFilter] = useState('All codes')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const loadHistory = async () => {
    try { setHistory(await request('/api/scans')) } catch { /* history remains usable once the API is available */ }
  }
  useEffect(() => { loadHistory() }, [])

  const rows = useMemo(() => (scan?.results || []).filter(row => {
    const matchesSearch = `${row.url} ${row.http_status || ''} ${row.error_message || ''}`.toLowerCase().includes(search.toLowerCase())
    const matchesStatus = status === 'All links' || row.classification === status
    const matchesKind = kind === 'All types' || row.link_type === kind
    const matchesHttp = httpFilter === 'All codes' || (httpFilter === 'No response' ? !row.http_status : String(row.http_status) === httpFilter)
    return matchesSearch && matchesStatus && matchesKind && matchesHttp
  }), [scan, search, status, kind, httpFilter])

  async function startScan(event) {
    event.preventDefault(); setError(''); setBusy(true); setScan(null)
    try {
      const report = await request('/api/scans', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ url: url.trim() }) })
      setScan(report); setPage('scan'); setSearch(''); setStatus('All links'); setKind('All types'); setHttpFilter('All codes'); await loadHistory()
    } catch (err) { setError(err.message || 'We could not complete the scan. Please check the URL and try again.') }
    finally { setBusy(false) }
  }

  async function openReport(id) {
    setError('')
    try { setScan(await request(`/api/scans/${id}`)); setPage('scan'); setSearch(''); setStatus('All links'); setKind('All types'); setHttpFilter('All codes') }
    catch (err) { setError(err.message) }
  }

  async function deleteReport(id) {
    try { await request(`/api/scans/${id}`, { method: 'DELETE' }); setHistory(items => items.filter(item => item.scan_id !== id)); if (scan?.scan_id === id) setScan(null) }
    catch (err) { setError(err.message) }
  }

  const exportCsv = () => { if (scan) window.location.href = `${API}/api/scans/${scan.scan_id}/export` }
  const counts = scan ? [
    { label: 'Working', count: scan.working_count, icon: CheckCircle2, color: 'working', note: 'Responding normally' },
    { label: 'Broken', count: scan.broken_count, icon: XCircle, color: 'broken', note: 'Errors confirmed' },
    { label: 'Redirected', count: scan.redirected_count, icon: ArrowUpRight, color: 'redirected', note: 'Sent elsewhere' },
    { label: 'Inaccessible', count: scan.inaccessible_count, icon: CircleHelp, color: 'inaccessible', note: 'Could not connect' },
    { label: 'Unknown', count: scan.unknown_count, icon: CircleHelp, color: 'unknown', note: 'Needs a closer look' },
  ] : []

  return <div className="app-shell">
    <header className="topbar"><div className="topbar-inner"><Brand /><nav className="main-nav" aria-label="Main navigation">
      <button className={`nav-item ${page === 'scan' ? 'active' : ''}`} onClick={() => setPage('scan')}><Activity size={17} />New scan</button>
      <button className={`nav-item ${page === 'history' ? 'active' : ''}`} onClick={() => { setPage('history'); loadHistory() }}><History size={17} />Scan history{history.length > 0 && <span className="nav-count">{history.length}</span>}</button>
    </nav><div className="local-pill"><span />Local workspace</div></div></header>

    <main className="page-wrap">
      {page === 'scan' ? <>
        <section className="hero"><div className="eyebrow"><span className="eyebrow-line" />LINK AUDIT <span className="eyebrow-dot">·</span> REPORT</div>
          <div className="hero-row"><div><h1>{scan ? 'Scan report' : 'Know every link is working.'}</h1><p>{scan ? 'A clear view of the links found on your webpage.' : 'Find broken links before your visitors do.'}</p></div>{scan && <button className="button button-secondary" onClick={() => { setScan(null); setUrl('') }}><ArrowLeft size={16} /> New scan</button>}</div>
        </section>

        {!scan && <section className="scan-card"><div className="section-heading"><div className="heading-icon"><Globe2 size={19} /></div><div><h2>Scan a webpage</h2><p>We’ll check every link found in the page’s HTML.</p></div></div>
          <form onSubmit={startScan} className="scan-form"><label className="input-label" htmlFor="page-url">WEBPAGE URL</label><div className={`url-input-wrap ${error ? 'has-error' : ''}`}><Link2 size={18} /><input id="page-url" type="url" placeholder="https://example.com/page" value={url} onChange={e => setUrl(e.target.value)} required disabled={busy} /><button className="button button-primary scan-button" type="submit" disabled={busy || !url.trim()}>{busy ? <><LoaderCircle size={16} className="spin" />Scanning</> : <>Start scan <ArrowRight size={16} /></>}</button></div>
            <div className="form-foot"><span><ShieldCheck size={14} />One webpage at a time · Safe public URLs only</span><span>Usually takes under a minute</span></div>{error && <div className="inline-error"><AlertCircle size={16} />{error}</div>}
          </form>
          {busy && <div className="scan-progress"><div className="progress-spinner"><LoaderCircle size={20} /></div><div><strong>Checking links across the page</strong><span>We’re fetching the webpage and checking each destination. This can take a moment.</span></div><div className="progress-track"><span /></div></div>}
        </section>}

        {scan && <>
          <section className="report-overview"><div className="report-url-block"><div className="report-kicker">SCANNED WEBPAGE</div><a className="report-url mono" href={scan.submitted_url} target="_blank" rel="noreferrer">{scan.submitted_url}<ExternalLink size={14} /></a><div className="report-meta"><span><Clock3 size={14} />{new Date(scan.scan_date).toLocaleString()}</span><span className="meta-divider" /><span><Link2 size={14} />{scan.total_links} unique {scan.total_links === 1 ? 'link' : 'links'} found</span></div></div>
            <button className="button button-secondary export-button" onClick={exportCsv}><FileDown size={16} />Export CSV</button></section>
          <section className="stats-grid">{counts.map(({ label, count, icon: Icon, color, note }) => <article className="stat-card" key={label}><div className={`stat-icon ${color}`}><Icon size={18} /></div><span className="stat-label">{label}</span><strong className="stat-count">{count}</strong><span className="stat-note">{note}</span></article>)}</section>
          <section className="results-card"><div className="results-header"><div><div className="results-title-row"><h2>Link results</h2><span className="results-total">{rows.length} of {scan.total_links}</span></div><p>Search and filter the links found on this page.</p></div><button className="button button-quiet" onClick={() => { setSearch(''); setStatus('All links'); setKind('All types'); setHttpFilter('All codes') }}><Filter size={15} />Reset filters</button></div>
            <div className="toolbar"><div className="search-field"><Search size={16} /><input aria-label="Search URLs" value={search} onChange={e => setSearch(e.target.value)} placeholder="Search URLs or status codes" /><kbd>⌘ K</kbd></div><label className="select-wrap"><select aria-label="Filter by classification" value={status} onChange={e => setStatus(e.target.value)}>{filters.map(filter => <option key={filter}>{filter}</option>)}</select><ChevronDown size={15} /></label><label className="select-wrap"><select aria-label="Filter by HTTP status" value={httpFilter} onChange={e => setHttpFilter(e.target.value)}><option>All codes</option>{[...new Set((scan.results || []).map(item => item.http_status).filter(Boolean))].sort((a,b) => a-b).map(code => <option key={code} value={String(code)}>{code}</option>)}<option>No response</option></select><ChevronDown size={15} /></label><label className="select-wrap"><select aria-label="Filter by link type" value={kind} onChange={e => setKind(e.target.value)}><option>All types</option><option>Internal</option><option>External</option></select><ChevronDown size={15} /></label></div>
            {rows.length ? <div className="table-scroll"><table><thead><tr><th>URL</th><th>TYPE</th><th>HTTP</th><th>STATUS</th><th>FINAL URL</th></tr></thead><tbody>{rows.map(row => <tr key={row.result_id}><td className="url-cell"><a href={row.url} target="_blank" rel="noreferrer" className="mono" title={row.url}>{row.url}<ExternalLink size={13} /></a>{row.error_message && <span className="row-error">{row.error_message}</span>}</td><td><span className={`type-label ${row.link_type.toLowerCase()}`}><span />{row.link_type}</span></td><td><span className={`http-code mono ${row.http_status >= 400 ? 'is-error' : ''}`}>{row.http_status || '—'}</span></td><td><StatusBadge value={row.classification} /></td><td className="url-cell final-cell">{row.final_url ? <a className="mono" href={row.final_url} target="_blank" rel="noreferrer" title={row.final_url}>{row.final_url}<ExternalLink size={13} /></a> : <span className="muted">—</span>}</td></tr>)}</tbody></table></div> : <Empty icon={Search} title={scan.total_links ? 'No matching links' : 'No hyperlinks found'} detail={scan.total_links ? 'Try another search or adjust your filters.' : 'This page did not contain any links to check.'} />}
            <div className="table-foot"><span>Showing {rows.length} {rows.length === 1 ? 'result' : 'results'}</span><span><ShieldCheck size={14} />403 and 429 responses are marked unknown</span></div>
          </section>
        </>}
        {!scan && !busy && <section className="how-it-works"><div className="how-title"><span className="how-icon"><Activity size={17} /></span><strong>A focused audit. Nothing more.</strong></div><div className="how-steps"><div><span className="step-number">01</span><span>Fetches one page</span></div><ArrowRight size={15} /><div><span className="step-number">02</span><span>Finds its links</span></div><ArrowRight size={15} /><div><span className="step-number">03</span><span>Checks each destination</span></div></div><p>We don’t crawl the rest of the website or run JavaScript. Your scans stay in this local workspace.</p></section>}
      </> : <>
        <section className="hero"><div className="eyebrow"><span className="eyebrow-line" />YOUR WORKSPACE</div><div className="hero-row"><div><h1>Scan history</h1><p>Revisit a report or clear scans you no longer need.</p></div><button className="button button-primary" onClick={() => { setPage('scan'); setScan(null) }}><Activity size={16} /> New scan</button></div></section>
        <section className="history-card"><div className="history-heading"><div><h2>Previous scans</h2><p>{history.length} {history.length === 1 ? 'saved report' : 'saved reports'}</p></div><span className="history-range">MOST RECENT FIRST</span></div>
          {history.length ? <div className="history-list">{history.map(item => <article className="history-row" key={item.scan_id}><div className="history-symbol"><Globe2 size={18} /></div><button className="history-main" onClick={() => openReport(item.scan_id)}><strong className="mono">{item.submitted_url}</strong><span>{new Date(item.scan_date).toLocaleString()}<i />{item.total_links} links<i /><span className={item.broken_count ? 'history-broken' : 'history-ok'}>{item.broken_count ? `${item.broken_count} broken` : 'No broken links'}</span></span></button><div className="history-stats"><span><Check size={14} />{item.working_count}</span><span className={item.broken_count ? 'history-broken' : ''}><X size={14} />{item.broken_count}</span></div><button className="icon-button" aria-label={`Delete scan ${item.scan_id}`} title="Delete scan" onClick={() => deleteReport(item.scan_id)}><Trash2 size={16} /></button><button className="open-report" aria-label="Open report" onClick={() => openReport(item.scan_id)}><ArrowDownRight size={17} /></button></article>)}</div> : <Empty icon={History} title="No scans yet" detail="Your completed link audits will show up here." />}
        </section>
        {error && <div className="inline-error history-error"><AlertCircle size={16} />{error}<button onClick={() => setError('')} aria-label="Dismiss"><X size={15} /></button></div>}
      </>}
      {page === 'scan' && error && scan && <div className="inline-error history-error"><AlertCircle size={16} />{error}<button onClick={() => setError('')} aria-label="Dismiss"><X size={15} /></button></div>}
    </main>
    <footer className="footer"><div className="footer-inner"><span>© {new Date().getFullYear()} DeadLink Detective</span><span><span className="footer-dot" />Local-first link auditing</span></div></footer>
  </div>
}
