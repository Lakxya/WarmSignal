import { useEffect, useState } from 'react'
import { Clock } from 'lucide-react'

function getRemainingSeconds(expiresAt) {
  const diff = Math.floor((new Date(expiresAt).getTime() - Date.now()) / 1000)
  return Math.max(0, diff)
}

export function CountdownBadge({ expiresAt }) {
  const [secondsLeft, setSecondsLeft] = useState(() => getRemainingSeconds(expiresAt))

  useEffect(() => {
    setSecondsLeft(getRemainingSeconds(expiresAt))
    const timer = setInterval(() => {
      setSecondsLeft(getRemainingSeconds(expiresAt))
    }, 1000)
    return () => clearInterval(timer)
  }, [expiresAt])

  const mins = Math.floor(secondsLeft / 60)
  const secs = secondsLeft % 60
  const formatted = `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
  const isExpired = secondsLeft <= 0
  const isUrgent = secondsLeft > 0 && secondsLeft <= 180

  const style = isExpired
    ? 'bg-rose-100 text-rose-800 border-rose-300'
    : isUrgent
    ? 'bg-amber-100 text-amber-900 border-amber-300'
    : 'bg-sky-50 text-sky-900 border-sky-200'

  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border text-xs font-mono font-semibold tabular-nums ${style}`}
    >
      <Clock className="h-3.5 w-3.5" aria-hidden="true" />
      {isExpired ? 'Expired (00:00)' : `${formatted} left`}
    </span>
  )
}
