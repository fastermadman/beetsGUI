// No sentence in code, and no code without a text (#184).
import { parseSync } from 'vite'
import { read, report, sources } from './files.mjs'

const catalogue = { ...JSON.parse(read('src/texts/server.en.json')), ...JSON.parse(read('src/texts/en.json')) }
const WORD = /\p{L}{2,}/u
const SENTENCE = /^\p{Lu}\p{Ll}*[,:]? \p{L}{2,}/u
const SPOKEN = ['title', 'alt', 'placeholder', 'aria-label', 'label']
// Where a string is a key or a path, never something shown.
const SKIP = ['ImportDeclaration', 'ExportNamedDeclaration', 'TSTypeAnnotation', 'TSInterfaceDeclaration']

const problems = []
for (const file of sources(['.ts', '.tsx'])) {
  const source = read(file)
  const { program, errors } = parseSync(file, source)
  if (errors.length) problems.push(`${file}: ${errors[0].message}`)
  const line = (node) => source.slice(0, node.start).split('\n').length
  const flag = (node, text) =>
    problems.push(`${file}:${line(node)}: "${text.trim()}" is written in code: put it in src/texts/en.json and use t()`)

  const visit = (node, parent) => {
    if (!node || typeof node.type !== 'string') return
    if (SKIP.includes(node.type) && node.source !== null) return
    if (node.type === 'JSXText' && WORD.test(node.value)) flag(node, node.value)
    else if (node.type === 'JSXAttribute') {
      const value = node.value
      if (SPOKEN.includes(node.name.name) && value?.type === 'Literal' && WORD.test(value.value)) flag(node, value.value)
    }
    const text = node.type === 'Literal' && typeof node.value === 'string' ? node.value
      : node.type === 'TemplateElement' ? node.value.cooked : null
    const inMarkup = parent?.type === 'JSXExpressionContainer' && parent.inChild
    const spokenAttribute = parent?.type === 'JSXAttribute' && SPOKEN.includes(parent.name.name)
    if (text && !spokenAttribute && (SENTENCE.test(text) || (inMarkup && WORD.test(text)))) flag(node, text)
    if (node.type === 'CallExpression' && node.callee.name === 't') {
      const code = node.arguments[0]
      if (code?.type === 'Literal' && !(code.value in catalogue)) {
        problems.push(`${file}:${line(node)}: no text for "${code.value}" in src/texts/en.json`)
      }
    }
    const isElement = node.type === 'JSXElement' || node.type === 'JSXFragment'
    for (const [key, child] of Object.entries(node)) {
      for (const item of Array.isArray(child) ? child : [child]) {
        if (item && typeof item === 'object') {
          if (isElement && key === 'children' && item.type === 'JSXExpressionContainer') item.inChild = true
          visit(item, node)
        }
      }
    }
  }
  visit(program)
}
report(problems)
