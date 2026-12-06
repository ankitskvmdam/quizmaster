// Render every $…$ in content/jee with KaTeX; write the slugs that fail to the JSON file given as the first argument.
// Usage: node scripts/jee-katex-check.mjs resources/jee-main/katex-bad.json, then rerun jee-practice.py with that file.
import fs from 'node:fs'
import path from 'node:path'
import { createRequire } from 'node:module'
const require = createRequire(path.resolve('package.json'))
const katex = require('katex')
const files = []
const walk = (d) => { for (const f of fs.readdirSync(d, { withFileTypes: true })) f.isDirectory() ? walk(path.join(d, f.name)) : f.name === 'questions.yaml' && files.push(path.join(d, f.name)) }
walk('content/jee')
let n = 0, bad = 0; const errs = {}; const badSlugs = new Set()
for (const f of files) {
  const txt = fs.readFileSync(f, 'utf8')
  let slug = ''
  for (const line of txt.split('\n')) {
    const m = line.match(/^- slug: "(.*)"/); if (m) slug = m[1]
    const v = line.match(/^\s+(?:stem|[A-D]): (".*")$/); if (!v) continue
    const s = JSON.parse(v[1])
    for (const mm of s.matchAll(/\$([^$]+)\$/g)) {
      n++
      try { katex.renderToString(mm[1], { throwOnError: true, strict: 'ignore' }) } catch (e) { bad++; badSlugs.add(slug); const k = String(e.message).replace(/position \d+.*/, '').slice(0, 70); errs[k] = (errs[k] || 0) + 1 }
    }
  }
}
console.log(n, 'expressions,', bad, 'fail, in', badSlugs.size, 'questions')
console.log(Object.entries(errs).sort((a, b) => b[1] - a[1]).slice(0, 12))
fs.writeFileSync(process.argv[2], JSON.stringify([...badSlugs]))
