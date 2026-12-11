/**
 * Render every question of a paper file through the app's Markdown (KaTeX) and list the ones that won't show
 * properly: KaTeX errors, a stray "$", or LaTeX left outside maths (\rho, \[ … \]). Prints their numbers, ready for
 * paper-from-pdf2quiz.py --skip. With several files and --json <out>, writes {paper slug: [numbers]} for
 * papers-batch.py --skips.
 *
 *     npx tsx scripts/paper-render-check.tsx content/exams/jee-main/2010/2010.yaml
 *     npx tsx scripts/paper-render-check.tsx --json skips.json content/exams/jee-main
 */
import React from 'react'
import { readFileSync, readdirSync, statSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { renderToStaticMarkup } from 'react-dom/server'
import { parse } from 'yaml'
import { Markdown } from '../components/markdown'

void React
const args = process.argv.slice(2)
const jsonAt = args.indexOf('--json')
const jsonOut = jsonAt >= 0 ? args.splice(jsonAt, 2)[1] : null
const all: Record<string, number[]> = {}
// A folder stands for every paper file in it, so a whole exam fits on a Windows command line.
const files = args.flatMap((a) =>
  statSync(a).isDirectory()
    ? readdirSync(a, { recursive: true, encoding: 'utf8' }).filter((f) => /\d.*\.yaml$/.test(f)).map((f) => join(a, f))
    : [a],
)
for (const file of files) {
const paper = parse(readFileSync(file, 'utf8')) as { slug: string; questions: { slug: string; stem: string; options?: Record<string, string> }[] }
const bad: number[] = []
for (const q of paper.questions) {
  const parts: [string, string][] = [['stem', q.stem], ...Object.entries(q.options ?? {}).map(([k, v]): [string, string] => [`option ${k}`, String(v)])]
  const problems: string[] = []
  for (const [where, md] of parts) {
    const html = renderToStaticMarkup(<Markdown variant="question" source={md} />)
    const text = html
      .replace(/<span class="katex">[\s\S]*?<\/annotation><\/semantics><\/math><\/span>/g, ' ')
      .replace(/<[^>]+>/g, ' ')
    if (html.includes('katex-error')) problems.push(`${where}: KaTeX error`)
    if (text.includes('$')) problems.push(`${where}: stray $`)
    const raw = text.match(/\\(?:[a-zA-Z]+|\[|\])/)
    if (raw) problems.push(`${where}: LaTeX outside maths (${raw[0]})`)
  }
  if (problems.length) {
    bad.push(Number(q.slug.split('-').at(-1)))
    console.log(q.slug, '|', problems.join('; '))
  }
}
console.log(file, bad.length ? `${bad.length} question(s) won't render: --skip ${bad.join(',')}` : `all ${paper.questions.length} questions render cleanly`)
if (bad.length) all[paper.slug] = bad
}
if (jsonOut) writeFileSync(jsonOut, JSON.stringify(all, null, 1))
