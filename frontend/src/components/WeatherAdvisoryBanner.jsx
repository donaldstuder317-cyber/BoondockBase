import { TriangleAlert } from 'lucide-react'
import { weekday } from '../utils/dates'

// The server decides whether an advisory is active; this component only words it.
export default function WeatherAdvisoryBanner({ advisory }) {
  if (!advisory?.active) return null

  const wind = advisory.reasons.includes('high_wind')
  const freeze = advisory.reasons.includes('freezing')
  const title =
    wind && freeze ? 'High wind + freeze advisory' : wind ? 'High wind advisory' : 'Freezing advisory'

  const details = []
  if (wind) details.push(`${advisory.peak_gust_mph} mph gusts ${weekday(advisory.peak_gust_date)}`)
  if (freeze) details.push(`Low ${advisory.lowest_low_f}°F ${weekday(advisory.lowest_low_date)}`)

  return (
    <div role="alert" className="flex items-center gap-3 rounded-2xl bg-restricted px-4 py-3 text-ink">
      <TriangleAlert aria-hidden="true" className="shrink-0" />
      <p className="font-display text-lg leading-snug">
        <strong className="font-bold uppercase">{title}</strong> · {details.join(' · ')}
      </p>
    </div>
  )
}
