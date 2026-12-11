import katex from 'katex'
import 'katex/contrib/mhchem'
import { readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import { parse } from 'yaml'
const root = process.argv[2]
const c = new Map()
for (const f of readdirSync(root, { recursive: true, encoding: 'utf8' }).filter((f) => /\d.*\.yaml$/.test(f))) {
  const p = parse(readFileSync(join(root, f), 'utf8'))
  for (const q of p.questions) for (const t of [q.stem, ...Object.values(q.options ?? {})]) {
    for (const m of String(t).matchAll(/\$\$([\s\S]+?)\$\$|\$([^$]+)\$/g)) {
      try { katex.renderToString(m[1] ?? m[2], { throwOnError: true, strict: 'ignore' }) } catch (e) {
        const k = e.message.replace(/at position \d+.*$/s, '').replace(/KaTeX parse error: /, '').slice(0, 70)
        c.set(k, (c.get(k) ?? 0) + 1)
      }
    }
  }
}
const ex=globalThis.ex;console.log([...c].sort((a, b) => b[1] - a[1]).slice(0, 30).map(([k, v]) => v + ' ' + k).join('\n'))
