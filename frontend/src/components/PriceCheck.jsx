import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { count, money, pct } from '../format.js'
import Verdict from './Verdict.jsx'

export default function PriceCheck({ state }) {
  const { product } = state
  const [price, setPrice] = useState(product.current_price)
  const [custom, setCustom] = useState('')
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    setPrice(product.current_price)
    setCustom('')
  }, [product.id, product.current_price])

  useEffect(() => {
    setError(null)
    api
      .evaluate(product.id, price)
      .then(setResult)
      .catch((e) => setError(e.message))
  }, [product.id, price, state.visitors])

  const est = result?.estimate
  return (
    <section className="card">
      <h2>Check a price</h2>
      <p className="muted">Pick a price for {product.name}. The panel tells you how good it really is and whether the bandit got it right.</p>
      <div className="price-picker">
        <div className="segmented" role="group" aria-label="Candidate prices">
          {product.prices.map((p) => (
            <button key={p} className={p === price ? 'active' : ''} aria-pressed={p === price} onClick={() => setPrice(p)}>
              {money(p)}
            </button>
          ))}
        </div>
        <form
          className="custom-price"
          onSubmit={(e) => {
            e.preventDefault()
            if (Number(custom) > 0) setPrice(Number(custom))
          }}
        >
          <input
            type="number"
            inputMode="decimal"
            min="0.01"
            step="0.01"
            placeholder="Other price"
            aria-label="Other price"
            value={custom}
            onChange={(e) => setCustom(e.target.value)}
          />
          <button type="submit">Check</button>
        </form>
      </div>
      {error && <p className="error">{error}</p>}
      {result && (
        <div className="check">
          <div className="check-item">
            <h4>Your price {money(result.price)}</h4>
            <p>
              True conversion <b>{pct(result.true_conversion)}</b>, so an average visitor is worth{' '}
              <b>{money(result.true_revenue, 3)}</b>: <b>{pct(result.share_of_best)}</b> of what the best candidate price
              earns.
            </p>
          </div>
          <div className="check-item">
            <h4>Bandit's estimate for this price</h4>
            {est ? (
              <p>
                {money(est.revenue, 3)} per visitor (90% interval {money(est.revenue_low, 3)}–{money(est.revenue_high, 3)}) after{' '}
                {count(est.shows)} views.{' '}
                {est.contains_truth ? (
                  <span className="good">The true value is inside the interval: the estimate is reliable.</span>
                ) : (
                  <span className="bad">The true value is outside the interval: the estimate is off.</span>
                )}
              </p>
            ) : (
              <p className="muted">The bandit only tests its five candidate prices, so it has no estimate for this one.</p>
            )}
          </div>
          <div className="check-item">
            <h4>
              Bandit's prediction {money(result.recommended_price)} <Verdict verdict={result.verdict} />
            </h4>
            <p>{result.verdict.message}</p>
            {Math.abs(result.recommended_price - result.price) > 0.004 && (
              <p>
                Compared with your price, the bandit's price earns{' '}
                <b className={result.recommended_vs_chosen >= 0 ? 'good' : 'bad'}>
                  {result.recommended_vs_chosen >= 0 ? '+' : ''}
                  {pct(result.recommended_vs_chosen)}
                </b>{' '}
                per visitor.
              </p>
            )}
          </div>
        </div>
      )}
    </section>
  )
}
