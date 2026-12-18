export type Pick = {
  ticker: string
  name: string | null
  sector: string | null
  industry: string | null
  conditions: Record<string, boolean>
  strength: number | null
  off_high: number | null
  eps_growth: number | null
  sales_growth: number | null
}
export type Run = { date: string; tickers: string[] }

// The five earnings checks, in plain words (rs_score is the separate strength score)
export const CHECKS: Record<string, string> = {
  '2q_eps_growth': 'Two strong quarters: EPS up 40%+ in each of the last two',
  acc_qs: 'Growth speeding up three quarters in a row',
  '2q_eps_vs_typical': 'Typical quarterly growth above 60%',
  annual_eps_growth: 'Annual EPS up 60%+ over three years',
  single_q_superhigh_eps: 'One blowout quarter: EPS up 300%+',
}

export const checksPassed = (p: Pick) => Object.keys(CHECKS).filter((k) => p.conditions[k]).length
export const nearHigh = (p: Pick) => p.off_high != null && p.off_high <= 0.2
export const pct = (v: number | null) => (v == null ? '—' : `${v >= 0 ? '+' : ''}${Math.round(v * 100)}%`)
export const shortDate = (d: string) =>
  new Date(`${d}T12:00:00`).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })

// Index of the run where a ticker's current streak began (only meaningful if it's in the last run)
export function streakStart(sets: Set<string>[], t: string) {
  let i = sets.length - 1
  while (i > 0 && sets[i - 1].has(t)) i--
  return i
}
