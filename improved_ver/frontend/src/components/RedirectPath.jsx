import { Repeat } from 'lucide-react'

// Shows every hop of a redirect chain: "301  https://a  ->  302  https://b  ->  200  https://c".
// `chain` is the list stored by the API: [{ url, status }, ...]. A hop with status null closes a redirect loop.
export default function RedirectPath({ chain, loop }) {
  const last = chain.length - 1
  return <div className={`redirect-path ${loop ? 'is-loop' : ''}`}>
    <div className="redirect-summary">
      <span><b>Original</b> <span className="mono">{chain[0].url}</span></span>
      <span><b>{loop ? 'Loops back to' : 'Final destination'}</b> <span className="mono">{chain[last].url}</span></span>
    </div>
    <ol>{chain.map((hop, index) => <li key={index}>
      <span className={`hop-status ${hop.status >= 400 ? 'bad' : hop.status >= 300 ? 'redirect' : hop.status ? 'ok' : 'loop'}`}>{hop.status || 'loop'}</span>
      <a className="mono" href={hop.url} target="_blank" rel="noreferrer" title={hop.url}>{hop.url}</a>
    </li>)}</ol>
    {loop && <div className="loop-note"><Repeat size={13} />Redirect loop: the final URL has already been visited, so browsers never reach a page.</div>}
  </div>
}
