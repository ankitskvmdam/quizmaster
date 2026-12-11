import 'server-only'
import { createClient } from '@/lib/supabase/server'
import { TEST_TYPES, rankSections, type SectionRow, type TestType } from '@/lib/analytics'

async function sectionRows(type: TestType): Promise<SectionRow[]> {
  const supabase = await createClient()
  const { data, error } = await supabase.rpc('my_section_stats', { p_type: type })
  if (error) throw new Error(`Could not load your analytics: ${error.message}`)
  return data
}

/**
 * The person's sections for a test type, ranked. With no type asked for, the type they have answered most in
 * (JEE when they haven't answered anything yet).
 */
export async function getAnalytics(asked: TestType | null) {
  let type: TestType
  let rows: SectionRow[]
  if (asked) {
    type = asked
    rows = await sectionRows(asked)
  } else {
    const all = await Promise.all(TEST_TYPES.map(async (t) => ({ type: t.slug, rows: await sectionRows(t.slug) })))
    const total = (r: SectionRow[]) => r.reduce((n, s) => n + s.answered, 0)
    const best = all.reduce((a, b) => (total(b.rows) > total(a.rows) ? b : a))
    type = best.type
    rows = best.rows
  }
  const answered = rows.reduce((n, s) => n + s.answered, 0)
  const correct = rows.reduce((n, s) => n + s.correct, 0)
  return { type, answered, correct, ...rankSections(rows) }
}
