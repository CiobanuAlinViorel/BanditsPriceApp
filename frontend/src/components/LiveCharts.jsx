import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { count, money, pct, POLICY_COLORS, PRICE_COLORS } from '../format.js'

// The padding keeps a wrapped legend (narrow screens) clear of the top axis tick.
export const LEGEND = { verticalAlign: 'top', wrapperStyle: { paddingBottom: 10 } }

export function BeliefChart({ state }) {
  const { beliefs, arms } = state
  const data = beliefs.x.map((x, i) => ({ x, ...Object.fromEntries(beliefs.densities.map((d, k) => [`p${k}`, d[i]])) }))
  return (
    <ResponsiveContainer width="100%" height={280}>
      <LineChart data={data} margin={{ top: 10, right: 20, bottom: 20, left: 0 }}>
        <CartesianGrid strokeDasharray="3 3" />
        <XAxis
          dataKey="x"
          type="number"
          domain={[0, 'dataMax']}
          tickFormatter={(v) => money(v)}
          label={{ value: 'revenue per visitor', position: 'insideBottom', offset: -10 }}
        />
        <YAxis hide />
        <Tooltip labelFormatter={(v) => `${money(v, 3)} per visitor`} formatter={(v, name) => [v.toFixed(2), name]} />
        <Legend {...LEGEND} />
        {arms.map((arm, k) => (
          <Line key={k} dataKey={`p${k}`} name={money(arm.price)} stroke={PRICE_COLORS[k]} dot={false} strokeWidth={2} isAnimationActive={false} />
        ))}
        {arms.map((arm, k) => (
          <ReferenceLine key={`truth${k}`} x={arm.true_revenue} stroke={PRICE_COLORS[k]} strokeDasharray="4 4" />
        ))}
      </LineChart>
    </ResponsiveContainer>
  )
}

export function LostRevenueChart({ history }) {
  const data = history.visitors.map((v, i) => ({
    v,
    bandit: history.revenue_lost[i],
    ab: history.revenue_lost_ab_test[i],
  }))
  return (
    <ResponsiveContainer width="100%" height={260}>
      <LineChart data={data} margin={{ top: 10, right: 20, bottom: 20, left: 10 }}>
        <CartesianGrid strokeDasharray="3 3" />
        <XAxis dataKey="v" type="number" domain={[0, 'dataMax']} tickFormatter={count} label={{ value: 'visitors', position: 'insideBottom', offset: -10 }} />
        <YAxis tickFormatter={(v) => money(v, 0)} />
        <Tooltip labelFormatter={(v) => `${count(v)} visitors`} formatter={(v, name) => [money(v), name]} />
        <Legend {...LEGEND} />
        <Line dataKey="ab" name="A/B test (even split)" stroke={POLICY_COLORS['A/B test']} dot={false} strokeWidth={2} isAnimationActive={false} />
        <Line dataKey="bandit" name="Thompson Sampling (live)" stroke={POLICY_COLORS['Thompson Sampling']} dot={false} strokeWidth={2} isAnimationActive={false} />
      </LineChart>
    </ResponsiveContainer>
  )
}

export function AllocationChart({ visitors, allocation, prices }) {
  const data = visitors.map((v, i) => ({ v, ...Object.fromEntries(allocation[i].map((s, k) => [`p${k}`, s])) }))
  return (
    <ResponsiveContainer width="100%" height={260}>
      <AreaChart data={data} margin={{ top: 10, right: 20, bottom: 20, left: 10 }}>
        <CartesianGrid strokeDasharray="3 3" />
        <XAxis dataKey="v" type="number" domain={[0, 'dataMax']} tickFormatter={count} label={{ value: 'visitors', position: 'insideBottom', offset: -10 }} />
        <YAxis tickFormatter={(v) => pct(v, 0)} domain={[0, 1]} />
        <Tooltip labelFormatter={(v) => `around visitor ${count(v)}`} formatter={(v, name) => [pct(v, 0), name]} />
        <Legend {...LEGEND} />
        {prices.map((price, k) => (
          <Area key={k} dataKey={`p${k}`} name={money(price)} stackId="1" type="stepAfter" stroke={PRICE_COLORS[k]} fill={PRICE_COLORS[k]} fillOpacity={0.75} isAnimationActive={false} />
        ))}
      </AreaChart>
    </ResponsiveContainer>
  )
}
