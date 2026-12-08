// Crawl depth and page limit controls for the scan form.
const depthOptions = [
  { value: 0, label: 'This page only' },
  { value: 1, label: 'Depth 1 · pages linked from it' },
  { value: 2, label: 'Depth 2' },
  { value: 3, label: 'Depth 3' },
]

export default function CrawlOptions({ depth, maxPages, onDepth, onMaxPages, disabled }) {
  return <div className="crawl-options">
    <label className="crawl-field"><span className="input-label">CRAWL DEPTH</span>
      <select value={depth} onChange={e => onDepth(Number(e.target.value))} disabled={disabled}>{depthOptions.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}</select>
    </label>
    <label className="crawl-field"><span className="input-label">MAX PAGES (1–50)</span>
      <input type="number" min="1" max="50" value={maxPages} onChange={e => onMaxPages(e.target.value)} disabled={disabled || depth === 0} />
    </label>
    <p className="crawl-hint">{depth === 0 ? 'Only the submitted page is read.' : `Follows internal links up to ${depth} ${depth === 1 ? 'step' : 'steps'} from the start page and stops after ${maxPages || '…'} pages.`} Images and #anchors are checked on every page read.</p>
  </div>
}
