// The server sends calendar dates like "2026-12-18" in the camp's own time zone. Building the Date
// at noon keeps the weekday correct no matter what time zone the browser is in.
export function weekday(dateString, style = 'short') {
  return new Date(`${dateString}T12:00:00`).toLocaleDateString('en-US', { weekday: style })
}
