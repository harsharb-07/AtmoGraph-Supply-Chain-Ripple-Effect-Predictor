export function apiFetch(path, options) {
  const url = new URL(path, window.location.origin)
  const ticker = new URLSearchParams(window.location.search).get('sec_ticker')
  if (ticker) url.searchParams.set('sec_ticker', ticker)
  return fetch(url, options)
}
