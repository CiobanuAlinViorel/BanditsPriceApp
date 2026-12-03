import { useEffect, useState } from 'react'
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api } from '../api.js'
import { count, money, pct, POLICY_COLORS } from '../format.js'
import { AllocationChart, LEGEND } from './LiveCharts.jsx'

const BANDS = ['A/B test', 'Thompson Sampling']

export default function ExperimentPanel({ product }) {
  const [visitors, setVisitors] = useState(20000)
  const [abShare, setAbShare] = useState(0.25)
  const [runs, setRuns] = useState(50)
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => setResult(null), [product.id])

  const run = async () => {
    setBusy(true)
    setError(null)
    try {
      setResult(await api.compare(product.id, { visitors, runs, ab_test_visitors: Math.round(visitors * abShare) }))
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  const names = result ? Object.keys(result.policies) : []
  const data = result?.visitors.map((v, i) => {
    const row = { v }
    for (const name of names) {
      const r = result.policies[name]
      row[name] = r.regret_mean[i]
      row[`${name} band`] = [r.regret_low[i], r.regret_high[i]]
      row[`${name} found`] = r.correct_rate[i]
    }
    return row
  })
  const leastLost = result && Math.min(...result.summary.map((r) => r.revenue_lost))
  const xAxis = (
    <XAxis dataKey="v" type="number" domain={[0, 'dataMax']} tickFormatter={count} label={{ value: 'visitors', position: 'insideBottom', offset: -10 }} />
  )
  // Put the label on the side of the line with more room, so it never runs into the axis on narrow charts.
  const abLabelSide = result && result.ab_test_visitors > result.visitors.at(-1) / 2 ? 'insideTopRight' : 'insideTopLeft'
  const abEnd = result && (
    <ReferenceLine x={result.ab_test_visitors} stroke="#888" strokeDasharray="4 4" label={{ value: 'A/B test ends', position: abLabelSide, fontSize: 12 }} />
  )

  return (
    <section className="card">
      <h2>Experiment: bandits vs. classic A/B test</h2>
      <p className="muted">
        Simulates many independent shops selling {product.name}, with the same visitors for every method. The A/B test
        splits visitors evenly over the five prices for a fixed period, then keeps the winner for everyone. Revenue lost =
        expected revenue missed compared with always charging the true best price.
      </p>
      <div className="form-row">
        <label className="field">
          Visitors
          <select value={visitors} onChange={(e) => setVisitors(Number(e.target.value))}>
            {[5000, 20000, 50000].map((n) => (
              <option key={n} value={n}>
                {count(n)}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          Simulated shops
          <select value={runs} onChange={(e) => setRuns(Number(e.target.value))}>
            {[20, 50, 100].map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </select>
        </label>
        <label className="field wide">
          <span>
            A/B test length: <b>{pct(abShare, 0)}</b> ({count(Math.round(visitors * abShare))} visitors)
          </span>
          <input type="range" min="0.05" max="1" step="0.05" value={abShare} onChange={(e) => setAbShare(Number(e.target.value))} />
        </label>
        <button className="primary" onClick={run} disabled={busy}>
          {busy ? 'Running…' : 'Run experiment'}
        </button>
      </div>
      {error && <p className="error">{error}</p>}
      {result && (
        <>
          <table className="stack three">
            <thead>
              <tr>
                <th>Method</th>
                <th className="num">Revenue lost (average per shop)</th>
                <th className="num">Share of best possible revenue</th>
                <th className="num">Shops that found the best price</th>
              </tr>
            </thead>
            <tbody>
              {result.summary.map((r) => (
                <tr key={r.policy} className={r.revenue_lost === leastLost ? 'highlight' : ''}>
                  <td>
                    <span className="dot" style={{ background: POLICY_COLORS[r.policy] }} />
                    {r.policy}
                  </td>
                  <td className="num" data-label="Lost per shop">
                    {money(r.revenue_lost)}
                  </td>
                  <td className="num" data-label="Of best revenue">
                    {pct(r.share_of_optimal_revenue)}
                  </td>
                  <td className="num" data-label="Found best price">
                    {pct(r.found_best_price, 0)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="charts two">
            <div>
              <h3>Cumulative revenue lost</h3>
              <ResponsiveContainer width="100%" height={300}>
                <ComposedChart data={data} margin={{ top: 10, right: 20, bottom: 20, left: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" />
                  {xAxis}
                  <YAxis tickFormatter={(v) => money(v, 0)} />
                  <Tooltip labelFormatter={(v) => `${count(v)} visitors`} formatter={(v, name) => [money(v), name]} />
                  <Legend {...LEGEND} />
                  {BANDS.map((name) => (
                    <Area key={name} dataKey={`${name} band`} stroke="none" fill={POLICY_COLORS[name]} fillOpacity={0.12} legendType="none" tooltipType="none" isAnimationActive={false} />
                  ))}
                  {names.map((name) => (
                    <Line key={name} dataKey={name} stroke={POLICY_COLORS[name]} dot={false} strokeWidth={2} isAnimationActive={false} />
                  ))}
                  {abEnd}
                </ComposedChart>
              </ResponsiveContainer>
              <p className="muted">Shaded: middle 80% of shops for A/B test and Thompson Sampling.</p>
            </div>
            <div>
              <h3>Shops whose current prediction is the true best price</h3>
              <ResponsiveContainer width="100%" height={300}>
                <LineChart data={data} margin={{ top: 10, right: 20, bottom: 20, left: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" />
                  {xAxis}
                  <YAxis domain={[0, 1]} tickFormatter={(v) => pct(v, 0)} />
                  <Tooltip labelFormatter={(v) => `${count(v)} visitors`} formatter={(v, name) => [pct(v, 0), name]} />
                  <Legend {...LEGEND} />
                  {names.map((name) => (
                    <Line key={name} dataKey={`${name} found`} name={name} stroke={POLICY_COLORS[name]} dot={false} strokeWidth={2} isAnimationActive={false} />
                  ))}
                  {abEnd}
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
          <div className="charts two">
            {BANDS.map((name) => (
              <div key={name}>
                <h3>{name}: who saw which price</h3>
                <AllocationChart visitors={result.visitors} allocation={result.policies[name].allocation} prices={result.prices} />
              </div>
            ))}
          </div>
        </>
      )}
    </section>
  )
}
