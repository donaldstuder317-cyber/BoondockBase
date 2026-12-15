import {
  Cloud,
  CloudDrizzle,
  CloudFog,
  CloudLightning,
  CloudRain,
  CloudSnow,
  CloudSun,
  Sun,
  Wind,
} from 'lucide-react'

// WMO weather codes used by Open-Meteo -> a label (for screen readers) and an icon.
function fromCode(code) {
  if (code === 0) return { label: 'clear', Icon: Sun }
  if (code <= 2) return { label: 'partly cloudy', Icon: CloudSun }
  if (code === 3) return { label: 'overcast', Icon: Cloud }
  if (code === 45 || code === 48) return { label: 'fog', Icon: CloudFog }
  if (code >= 51 && code <= 57) return { label: 'drizzle', Icon: CloudDrizzle }
  if ((code >= 61 && code <= 67) || (code >= 80 && code <= 82)) return { label: 'rain', Icon: CloudRain }
  if ((code >= 71 && code <= 77) || code === 85 || code === 86) return { label: 'snow', Icon: CloudSnow }
  if (code >= 95) return { label: 'thunderstorms', Icon: CloudLightning }
  return { label: 'mixed conditions', Icon: Cloud }
}

// On a high-wind day the wind icon wins, like the mockup's Friday and Saturday columns.
export function describeWeather(code, highWind) {
  return highWind ? { label: 'high winds', Icon: Wind } : fromCode(code)
}
