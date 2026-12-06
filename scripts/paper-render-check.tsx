/**
 * Render every question of a paper file through the app's Markdown (KaTeX) and list the ones that won't show
 * properly: KaTeX errors, a stray "$", or LaTeX left outside maths (\rho, \[ … \]). Prints their numbers, ready for
 * paper-from-pdf2quiz.py --skip.
 *
 *     npx tsx scripts/paper-render-check.tsx content/exams/jee-main/2010/2010.yaml
 */
import React from 'react'
import { readFileSync } from 'node:fs'
import { renderToStaticMarkup } from 'react-dom/server'
import { parse } from 'yaml'
import { Markdown } from '../components/markdown'

void React
const paper = parse(readFileSync(process.argv[2], 'utf8')) as { questions: { slug: string; stem: string; options?: Record<string, string> }[] }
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
console.log(bad.length ? `${bad.length} question(s) won't render: --skip ${bad.join(',')}` : `all ${paper.questions.length} questions render cleanly`)
