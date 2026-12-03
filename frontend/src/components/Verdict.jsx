const LABELS = { correct: 'Correct', close: 'Almost', wrong: 'Wrong', learning: 'Still learning' }

export default function Verdict({ verdict }) {
  return <span className={`badge ${verdict.status}`}>{LABELS[verdict.status]}</span>
}
