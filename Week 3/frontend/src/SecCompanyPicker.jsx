import { useEffect, useState } from 'react'
import { apiFetch } from './api'

export default function SecCompanyPicker({ ticker }) {
  const [query, setQuery] = useState('')
  const [results, setResults] = useState(null)
  const [error, setError] = useState(false)

  useEffect(() => {
    if (!query.trim()) return
    const controller = new AbortController()
    const timer = setTimeout(async () => {
      try {
        const params = new URLSearchParams({ q: query.trim() })
        const response = await apiFetch('/api/sec/companies?' + params, { signal: controller.signal })
        if (!response.ok) throw new Error('Search unavailable')
        setResults(await response.json())
      } catch {
        if (!controller.signal.aborted) setError(true)
      }
    }, 180)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [query])

  return <section className="panel sec-picker">
    <label>Explore SEC companies <small>Current ticker {ticker}</small>
      <input type="search" value={query} placeholder="Company name or ticker" maxLength={100}
        onChange={event => { setQuery(event.target.value); setResults(null); setError(false) }}/>
    </label>
    {error && <p role="alert">Company search is unavailable.</p>}
    {results?.length === 0 && <p role="status">No matching SEC filers.</p>}
    {results?.length > 0 && <ul aria-label="Matching SEC companies">
      {results.map(company => {
        const url = new URL(window.location.href)
        url.searchParams.set('sec_ticker', company.ticker)
        return <li key={company.ticker}><a href={url}>{company.name} ({company.ticker})</a></li>
      })}
    </ul>}
  </section>
}
