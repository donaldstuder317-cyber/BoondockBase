import { describeWeather } from '../utils/weather'
import { weekday } from '../utils/dates'

export default function SevenDayForecastCard({ days }) {
  return (
    <section
      aria-labelledby="forecast-heading"
      className="rounded-3xl border border-field-line bg-field/70 p-4"
    >
      <h2 id="forecast-heading" className="font-display text-2xl font-semibold uppercase tracking-wide text-khaki">
        7-Day Forecast
      </h2>
      <ul className="mt-3 grid grid-cols-7 text-center">
        {days.map((day) => {
          const { label, Icon } = describeWeather(day.weather_code, day.high_wind)
          const flagged = day.high_wind || day.freezing
          return (
            <li
              key={day.date}
              aria-label={`${weekday(day.date, 'long')}: ${label}, high ${day.high_f}, low ${day.low_f}, gusts ${day.gust_mph} miles per hour`}
              className="flex flex-col items-center gap-1 border-l border-field-line first:border-l-0"
            >
              <span aria-hidden="true" className="font-display text-base uppercase text-cream">
                {weekday(day.date)}
              </span>
              <Icon aria-hidden="true" size={22} className="text-khaki" />
              <span aria-hidden="true" className={`text-xs ${flagged ? 'font-bold text-restricted' : 'text-cream'}`}>
                {day.high_f}°/{day.low_f}°
              </span>
              <span aria-hidden="true" className={`text-xs ${day.high_wind ? 'font-bold text-restricted' : 'text-cream'}`}>
                {day.gust_mph}mph
              </span>
            </li>
          )
        })}
      </ul>
      <p className="mt-3 text-xs text-khaki">Wind shows each day's peak gusts.</p>
    </section>
  )
}
