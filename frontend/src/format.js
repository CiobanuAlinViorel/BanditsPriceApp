export const money = (x, digits = 2) => `£${Number(x).toFixed(digits)}`
export const pct = (x, digits = 1) => `${(x * 100).toFixed(digits)}%`
export const count = (x) => Number(x).toLocaleString('en-GB')

export const PRICE_COLORS = ['#4e79a7', '#f28e2b', '#e15759', '#76b7b2', '#59a14f']
export const POLICY_COLORS = {
  'A/B test': '#e15759',
  'Epsilon-greedy': '#f28e2b',
  UCB1: '#9c755f',
  'Thompson Sampling': '#4e79a7',
}
