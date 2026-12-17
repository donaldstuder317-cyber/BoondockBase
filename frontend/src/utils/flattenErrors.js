// Turns DRF's { field: ["msg", ...] } into { field: "msg ..." } for inline display.
export default function flattenErrors(data) {
  const out = {}
  Object.entries(data ?? {}).forEach(([key, value]) => {
    out[key] = Array.isArray(value) ? value.join(' ') : String(value)
  })
  return out
}
