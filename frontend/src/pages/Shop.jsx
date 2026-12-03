import { useEffect, useState } from 'react'
import { api } from '../api.js'
import ProductImage from '../components/ProductImage.jsx'
import { count, money, pct } from '../format.js'

const STEPS = [
  ['View a price', 'The bandit picks one of five candidate prices, just for you.'],
  ['Buy or leave', 'Buy only if the price is worth it to you: your answer is its feedback.'],
  ['It learns', 'Prices that earn more per visitor get shown more and more often.'],
]

function ProductCard({ product, onOutcome }) {
  const [visit, setVisit] = useState(null)
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  const run = async (action) => {
    setBusy(true)
    setError(null)
    try {
      await action()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  const open = () =>
    run(async () => {
      setVisit(await api.visit(product.id))
      setResult(null)
    })

  const decide = (bought) =>
    run(async () => {
      await api.outcome(visit.visit_id, bought)
      setResult(bought ? 'bought' : 'left')
      onOutcome(bought, visit.price)
    })

  const stage = result ?? (visit ? 'priced' : 'idle')
  return (
    <article className={`card product ${stage}`}>
      <ProductImage product={product}>
        {result && <span className={`chip ${result}`}>{result === 'bought' ? 'Bought' : 'Left'}</span>}
      </ProductImage>
      <h3>{product.name}</h3>
      <div className="price-slot" aria-live="polite">
        {visit ? (
          <span key={visit.visit_id} className="price">
            {money(visit.price)}
          </span>
        ) : (
          <span className="price unknown" aria-hidden="true">
            £?.??
          </span>
        )}
      </div>
      <div className="actions">
        {stage === 'idle' && (
          <button className="primary" disabled={busy} onClick={open}>
            View price
          </button>
        )}
        {stage === 'priced' && (
          <>
            <button className="primary" disabled={busy} onClick={() => decide(true)}>
              Buy
            </button>
            <button disabled={busy} onClick={() => decide(false)}>
              Leave
            </button>
          </>
        )}
        {result && (
          <button disabled={busy} onClick={open}>
            Next visitor
          </button>
        )}
      </div>
      {error && <p className="error">{error}</p>}
    </article>
  )
}

function SimulatePanel({ products }) {
  const [productId, setProductId] = useState('all')
  const [visitors, setVisitors] = useState(1000)
  const [busy, setBusy] = useState(false)
  const [results, setResults] = useState([])
  const [error, setError] = useState(null)

  const run = async () => {
    setBusy(true)
    setError(null)
    try {
      const targets = productId === 'all' ? products : products.filter((p) => p.id === productId)
      const out = []
      for (const product of targets) {
        out.push({ product, ...(await api.simulate(product.id, visitors)) })
      }
      setResults(out)
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card">
      <h2>Simulated customers</h2>
      <p className="muted">
        Send virtual visitors through the shop. Each one has a hidden maximum price (calibrated on the real sales data)
        and buys only if the price the bandit shows is below it.
      </p>
      <div className="toolbar">
        <select className="grow" aria-label="Product" value={productId} onChange={(e) => setProductId(e.target.value)}>
          <option value="all">All products</option>
          {products.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
        <select aria-label="Number of visitors" value={visitors} onChange={(e) => setVisitors(Number(e.target.value))}>
          {[100, 1000, 5000].map((n) => (
            <option key={n} value={n}>
              {count(n)} visitors
            </option>
          ))}
        </select>
        <button className="primary" onClick={run} disabled={busy || products.length === 0}>
          {busy ? 'Simulating…' : 'Send visitors'}
        </button>
      </div>
      {error && <p className="error">{error}</p>}
      {results.length > 0 && (
        <table className="stack">
          <thead>
            <tr>
              <th>Product</th>
              <th className="num">Visitors</th>
              <th className="num">Purchases</th>
              <th className="num">Revenue</th>
              <th className="num">Bandit's best price now</th>
            </tr>
          </thead>
          <tbody>
            {results.map(({ product, visitors: n, purchases, revenue, state }) => (
              <tr key={product.id}>
                <td>
                  <span className="product-cell">
                    <ProductImage product={product} className="mini" />
                    {product.name}
                  </span>
                </td>
                <td className="num" data-label="Visitors">
                  {count(n)}
                </td>
                <td className="num" data-label="Purchases">
                  {count(purchases)}
                </td>
                <td className="num" data-label="Revenue">
                  {money(revenue)}
                </td>
                <td className="num" data-label="Best price">
                  {money(state.recommended_price)} <span className="muted">({pct(state.verdict.confidence, 0)} sure)</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  )
}

export default function Shop() {
  const [products, setProducts] = useState([])
  const [session, setSession] = useState({ visits: 0, purchases: 0, spent: 0 })
  const [error, setError] = useState(null)

  useEffect(() => {
    api.products().then(setProducts).catch((e) => setError(e.message))
  }, [])

  const onOutcome = (bought, price) =>
    setSession((s) => ({
      visits: s.visits + 1,
      purchases: s.purchases + (bought ? 1 : 0),
      spent: s.spent + (bought ? price : 0),
    }))

  const loading = products.length === 0 && !error
  return (
    <>
      <section className="intro hero">
        <div className="hero-text">
          <h1>Would you buy it at this price?</h1>
          <p className="lead">
            Every time you view a product, a <b>Thompson Sampling</b> bandit picks one of five candidate prices for you.
            Buy or leave: your decision is its feedback.
          </p>
          <p className="muted">
            The products and their price sensitivity come from a real UK online gift shop (UCI Online Retail II).
          </p>
        </div>
        <ol className="steps">
          {STEPS.map(([title, text], i) => (
            <li key={title}>
              <span className="step-num">{i + 1}</span>
              <span>
                <b>{title}</b>
                <span className="step-text">{text}</span>
              </span>
            </li>
          ))}
        </ol>
        <div className="session" aria-live="polite">
          <span className="field-label">Your session</span>
          <dl>
            <div>
              <dt>Visits</dt>
              <dd>{count(session.visits)}</dd>
            </div>
            <div>
              <dt>Purchases</dt>
              <dd>{count(session.purchases)}</dd>
            </div>
            <div>
              <dt>Spent</dt>
              <dd>{money(session.spent)}</dd>
            </div>
          </dl>
        </div>
      </section>
      {error && <p className="alert error">Cannot reach the API: {error}</p>}
      <div className="grid">
        {loading &&
          Array.from({ length: 8 }, (_, i) => (
            <div key={i} className="card product skeleton" aria-hidden="true">
              <div className="thumb" />
              <div className="bar" />
              <div className="bar short" />
              <div className="bar action" />
            </div>
          ))}
        {products.map((p) => (
          <ProductCard key={p.id} product={p} onOutcome={onOutcome} />
        ))}
      </div>
      <SimulatePanel products={products} />
    </>
  )
}
