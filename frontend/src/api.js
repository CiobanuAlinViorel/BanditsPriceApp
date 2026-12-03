async function request(path, options = {}) {
  const response = await fetch(`/api${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  if (!response.ok) {
    const body = await response.json().catch(() => ({}))
    const detail = Array.isArray(body.detail) ? body.detail.map((d) => d.msg).join(', ') : body.detail
    throw new Error(detail ?? `${response.status} ${response.statusText}`)
  }
  return response.json()
}

const post = (path, body) => request(path, { method: 'POST', body: body && JSON.stringify(body) })

export const api = {
  products: () => request('/products'),
  visit: (productId) => post(`/products/${productId}/visit`),
  outcome: (visitId, bought) => post(`/visits/${visitId}/outcome`, { bought }),
  overview: () => request('/admin/products'),
  state: (productId) => request(`/admin/products/${productId}`),
  simulate: (productId, visitors) => post(`/admin/products/${productId}/simulate`, { visitors }),
  reset: (productId) => post(`/admin/products/${productId}/reset`),
  evaluate: (productId, price) => request(`/admin/products/${productId}/evaluate?price=${price}`),
  compare: (productId, body) => post(`/admin/products/${productId}/compare`, body),
}
