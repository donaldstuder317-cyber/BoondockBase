// WCAG 2.x contrast checker for the BoondockBase palette. No dependencies: node scripts/contrast.mjs
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'

const css = readFileSync(join(dirname(fileURLToPath(import.meta.url)), '../src/index.css'), 'utf8')
const color = {}
for (const [, name, hex] of css.matchAll(/--color-([a-z-]+):\s*(#[0-9a-fA-F]{6})/g)) color[name] = hex

const channel = (v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)
const luminance = (hex) => {
  const [r, g, b] = [1, 3, 5].map((i) => channel(parseInt(hex.slice(i, i + 2), 16) / 255))
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}
// Blend a foreground colour at `alpha` over a background (for text like text-cream/60).
const blend = (fg, bg, alpha) =>
  '#' +
  [1, 3, 5]
    .map((i) => {
      const f = parseInt(fg.slice(i, i + 2), 16)
      const b = parseInt(bg.slice(i, i + 2), 16)
      return Math.round(f * alpha + b * (1 - alpha)).toString(16).padStart(2, '0')
    })
    .join('')
const ratio = (a, b) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return (hi + 0.05) / (lo + 0.05)
}

// [label, foreground, background, minimum ratio]. 4.5 = normal text, 3 = large text and UI borders.
const checks = [
  ['Body text on page', color.cream, color.ink, 4.5],
  ['Body text on cards', color.cream, color.field, 4.5],
  ['Muted text on page', color.khaki, color.ink, 4.5],
  ['Muted text on cards', color.khaki, color.field, 4.5],
  ['Small text on olive (chips, pills)', color.cream, color.olive, 4.5],
  ['Hover state of olive', color.cream, color['olive-dark'], 4.5],
  ['Error text on page', color.danger, color.ink, 4.5],
  ['Error text on cards', color.danger, color.field, 4.5],
  ['Placeholder (cream/60) on cards', blend(color.cream, color.field, 0.6), color.field, 4.5],
  ['Public badge', color.ink, color.public, 4.5],
  ['Restricted badge', color.ink, color.restricted, 4.5],
  ['Private badge', color.ink, color.private, 4.5],
  ['Input border on cards', color['field-line'], color.field, 3],
  ['Input border on page', color['field-line'], color.ink, 3],
]

let failed = 0
for (const [label, fg, bg, min] of checks) {
  const value = ratio(fg, bg)
  const ok = value >= min
  if (!ok) failed += 1
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${value.toFixed(2).padStart(5)}  (needs ${min})  ${label}`)
}
console.log(failed ? `\n${failed} check(s) failed.` : '\nAll contrast checks pass.')
process.exit(failed ? 1 : 0)
