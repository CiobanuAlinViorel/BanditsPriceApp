import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import ArmsTable from '../components/ArmsTable.jsx'
import ExperimentPanel from '../components/ExperimentPanel.jsx'
import { AllocationChart, BeliefChart, LostRevenueChart } from '../components/LiveCharts.jsx'
import PriceCheck from '../components/PriceCheck.jsx'
import ProductImage from '../components/ProductImage.jsx'
import Verdict from '../components/Verdict.jsx'
import { count, money, pct } from '../format.js'

const PHONE = window.matchMedia('(max-width: 640px)') // same breakpoint as the stacked tables in styles.css

function Overview({ rows, selected, onSelect }) {
  return (
    <section className="card">
      <h2>All products</h2>
      <p className="muted">Select a product to see what the bandit has learned about it.</p>
      {rows.length === 0 && <p className="muted">Loading products…</p>}
      <table className="clickable stack overview">
        <thead>
          <tr>
            <th>Product</th>
            <th className="num">Current price</th>
            <th className="num">Visitors</th>
            <th className="num">Bandit predicts</th>
            <th className="num truth">True best price</th>
            <th>Prediction</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id} className={r.id === selected ? 'highlight' : ''} onClick={() => onSelect(r.id)}>
              <td>
                <span className="product-cell">
                  <ProductImage product={r} className="mini" />
                  {r.name}
                </span>
              </td>
              <td className="num" data-label="Current">
                {money(r.current_price)}
              </td>
              <td className="num" data-label="Visitors">
                {count(r.visitors)}
              </td>
              <td className="num" data-label="Predicts">
                {r.visitors > 0 ? (
                  <>
                    {money(r.recommended_price)} <span className="muted">({pct(r.verdict.confidence, 0)} sure)</span>
                  </>
                ) : (
                  <span className="muted">no data yet</span>
                )}
              </td>
              <td className="num truth" data-label="True best">
                {money(r.best_price)}
              </td>
              <td>
                <Verdict verdict={r.verdict} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  )
}

function Stat({ label, value, sub }) {
  return (
    <div className="stat">
      <div className="label">{label}</div>
      <div className="value">{value}</div>
      {sub && <div className="sub">{sub}</div>}
    </div>
  )
}

export default function Admin() {
  const [rows, setRows] = useState([])
  const [selected, setSelected] = useState(null)
  const [state, setState] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const details = useRef(null)
  const jumpToDetails = useRef(false)

  const refreshOverview = useCallback(() => api.overview().then(setRows), [])

  useEffect(() => {
    refreshOverview().catch((e) => setError(e.message))
  }, [refreshOverview])

  useEffect(() => {
    if (!selected && rows.length) setSelected(rows[0].id)
  }, [rows, selected])

  useEffect(() => {
    if (!selected) return
    let current = true
    api
      .state(selected)
      .then((s) => current && setState(s))
      .catch((e) => current && setError(e.message))
    return () => {
      current = false
    }
  }, [selected])

  // On phones the details are far below the stacked product list: bring them into view after a selection.
  const showDetails = () => {
    const el = details.current
    if (el && PHONE.matches && el.getBoundingClientRect().top > window.innerHeight - 150) el.scrollIntoView()
  }

  useEffect(() => {
    if (jumpToDetails.current && state?.product.id === selected) {
      jumpToDetails.current = false
      showDetails()
    }
  }, [state, selected])

  const select = (id) => {
    if (id !== selected) {
      jumpToDetails.current = true
      setSelected(id)
    } else if (state?.product.id === id) showDetails()
  }

  const act = async (action) => {
    setBusy(true)
    setError(null)
    try {
      const out = await action()
      const next = out.state ?? out
      // Ignore the result if another product was selected while the action ran.
      setState((shown) => (shown.product.id === next.product.id ? next : shown))
      await refreshOverview()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  const p = state?.product
  const reset = () => {
    if (window.confirm(`Reset the bandit for ${p.name}? This deletes every visit recorded for this product.`))
      act(() => api.reset(p.id))
  }

  return (
    <>
      <section className="intro">
        <h1>Admin panel</h1>
        <p className="lead">
          The simulator knows each product's true demand curve, which the bandit never sees. That lets us grade the
          bandit's predicted best price and measure how much revenue it lost while learning.
        </p>
      </section>
      {error && <p className="alert error">{error}</p>}
      <Overview rows={rows} selected={selected} onSelect={select} />
      {state && (
        <div ref={details} className={`details${p.id === selected ? '' : ' loading'}`} inert={p.id !== selected}>
          <section className="card">
            <div className="product-head">
              <div className="product-info">
                <div className="product-title">
                  <ProductImage product={p} className="small" />
                  <h2>{p.name}</h2>
                </div>
                <p className="muted">
                  Stock code {p.id} · current price {money(p.current_price)} · candidate prices{' '}
                  {p.prices.map((x) => money(x)).join(', ')}
                </p>
                <p className="muted">
                  Price sensitivity from the data: elasticity <b>{p.elasticity.toFixed(2)}</b> (raw estimate{' '}
                  {p.data.elasticity_raw.toFixed(2)} ± {p.data.elasticity_se.toFixed(2)} from {p.data.weeks} weeks at list
                  prices {p.data.price_levels.map((x) => money(x)).join(' / ')}, shrunk towards −1). Assumed conversion at
                  the current price: {pct(p.base_conversion, 0)}.
                </p>
              </div>
              <div className="sim-actions">
                <span className="field-label">Send simulated visitors</span>
                {[100, 1000, 5000].map((n) => (
                  <button key={n} disabled={busy} onClick={() => act(() => api.simulate(p.id, n))}>
                    +{count(n)}
                  </button>
                ))}
                <button className="danger" disabled={busy} onClick={reset}>
                  Reset bandit
                </button>
              </div>
            </div>
            <div className="stats">
              <Stat label="Visitors" value={count(state.visitors)} sub={`${count(state.purchases)} purchases`} />
              <Stat label="Revenue" value={money(state.revenue)} />
              <Stat
                label="Revenue lost while learning"
                value={money(state.revenue_lost)}
                sub={`An A/B test with the same visitors: ${money(state.revenue_lost_ab_test)}`}
              />
              <Stat
                label="Bandit's predicted best price"
                value={
                  state.visitors > 0 ? (
                    <>
                      {money(state.recommended_price)} <Verdict verdict={state.verdict} />
                    </>
                  ) : (
                    <span className="muted">no data yet</span>
                  )
                }
                sub={`${state.visitors > 0 ? `${pct(state.verdict.confidence, 0)} sure · ` : ''}true best ${money(p.best_price)}`}
              />
            </div>
            <p className={`verdict-message ${state.verdict.status}`}>{state.verdict.message}</p>
            <ArmsTable state={state} />
          </section>

          <PriceCheck state={state} />

          <section className="card">
            <h2>What the bandit believes</h2>
            <p className="muted">
              Each curve is the bandit's belief about how much one visitor is worth at that price: wide means unsure,
              narrow means confident. Dashed lines are the true values, which the bandit never sees.
            </p>
            <BeliefChart state={state} />
          </section>

          {state.visitors > 0 && (
            <div className="charts two">
              <section className="card">
                <h2>Revenue lost while learning</h2>
                <p className="muted">Live bandit vs. an A/B test that splits the same visitors evenly over the five prices.</p>
                <LostRevenueChart history={state.history} />
              </section>
              <section className="card">
                <h2>Who saw which price</h2>
                <p className="muted">Share of visitors shown each price over time: the bandit moves traffic to what sells best.</p>
                <AllocationChart visitors={state.history.visitors} allocation={state.history.allocation} prices={p.prices} />
              </section>
            </div>
          )}

          <ExperimentPanel product={p} />
        </div>
      )}
    </>
  )
}
