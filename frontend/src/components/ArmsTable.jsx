import { count, money, pct, PRICE_COLORS } from '../format.js'

export default function ArmsTable({ state }) {
  const best = state.product.best_arm
  return (
    <div className="table-scroll">
      <table className="arms">
        <thead>
          <tr>
            <th>Price</th>
            <th className="num">Shown</th>
            <th className="num">Sold</th>
            <th className="num">Bandit: conversion (90% interval)</th>
            <th className="num">Bandit: revenue / visitor</th>
            <th className="num">P(best)</th>
            <th className="num truth">True conversion</th>
            <th className="num truth">True revenue / visitor</th>
          </tr>
        </thead>
        <tbody>
          {state.arms.map((arm, k) => (
            <tr key={arm.price} className={k === state.recommended_arm ? 'highlight' : ''}>
              <td>
                <span className="dot" style={{ background: PRICE_COLORS[k] }} />
                {money(arm.price)}
                <span className="tags">
                  {k === state.recommended_arm && <span className="tag predicted">predicted</span>}
                  {k === best && <span className="tag best">true best</span>}
                </span>
              </td>
              <td className="num">{count(arm.shows)}</td>
              <td className="num">{count(arm.sales)}</td>
              <td className="num">
                {pct(arm.conversion)}
                <span className="muted sub">
                  {pct(arm.conversion_low)}–{pct(arm.conversion_high)}
                </span>
              </td>
              <td className="num">{money(arm.revenue, 3)}</td>
              <td className="num">{pct(arm.prob_best, 0)}</td>
              <td className="num truth">{pct(arm.true_conversion)}</td>
              <td className="num truth">{money(arm.true_revenue, 3)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
