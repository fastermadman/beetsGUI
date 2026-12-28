// No raw colour, size, duration or style= outside tokens.css, parts/ and draw/
// (canvas drawing). docs/building.md, "Right from the first line".
import { read, report, sources } from './files.mjs'

const rules = [
  ['raw colour', /#(?:[0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{3,4})(?![\w-])|\b(?:rgba?|hsla?|hwb|oklab|oklch|lab|lch)\(/i],
  ['named colour', /(?:color|background|border|outline|shadow|fill|stroke)[\w-]*\s*[:=][^;{}]*(?<![\w-])(?:white|black|red|green|blue|yellow|orange|purple|pink|brown|gr[ae]y)(?![\w-])/i],
  ['raw size or duration', /(?<![\w.#-])(?!0(?:px|rem|em|ms|s)\b)\d*\.?\d+(?:px|rem|em|pt|vh|vw|ms|s)\b/],
  ['style=', /\bstyle\s*=|\.style\./],
]

const problems = []
for (const file of sources(['.css', '.ts', '.tsx', '.html'])) {
  if (file === 'src/tokens.css' || file.startsWith('src/parts/') || file.startsWith('src/draw/')) continue
  // Comments are not code, and the font face describes the font file, not the look.
  const text = read(file).replace(/@font-face\s*\{[^}]*\}|\/\*[\s\S]*?\*\/|(?<![^\s])\/\/.*/g,
    (block) => block.replace(/[^\n]/g, ''))
  text.split('\n').forEach((line, i) => {
    for (const [what, pattern] of rules) {
      const hit = line.match(pattern)
      if (hit) problems.push(`${file}:${i + 1}: ${what} "${hit[0]}": use a token from src/tokens.css`)
    }
  })
}
report(problems)
