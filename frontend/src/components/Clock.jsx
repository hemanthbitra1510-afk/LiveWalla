import { useEffect, useState } from 'react'

/** A ticking 24-hour clock, e.g. "10 Dec 2026 · 14:32:05". */
export default function Clock({ withDate, className = '' }) {
  const [now, setNow] = useState(() => new Date())

  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000)
    return () => clearInterval(t)
  }, [])

  const date = now.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' })
  const time = now.toLocaleTimeString('en-GB', { hour12: false })
  return <span className={`clock ${className}`}>{withDate && <>{date} · </>}{time}</span>
}
