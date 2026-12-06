/** 1.2 minutes per question, rounded up. */
export function defaultMinutes(count: number) {
  return Math.ceil(count * 1.2)
}

// ---------------------------------------------------------------------------
// The step-by-step builder (/new/build): sections of chapters, any count from 5 to 150
// ---------------------------------------------------------------------------
export const MAX_SECTIONS = 10
export const BUILT_MIN = 5
export const BUILT_MAX = 150

export type BuiltTestValue = { sections: string[][]; count: number; mode: 'timed' | 'practice'; durationSec: number | null; title: string | null }

export function parseBuiltTest(form: FormData): { ok: true; value: BuiltTestValue } | { ok: false; error: string } {
  let sections: string[][]
  try {
    const raw: unknown = JSON.parse(String(form.get('sections') ?? '[]'))
    if (!Array.isArray(raw)) throw new Error()
    sections = raw.map((s) => (Array.isArray(s) ? [...new Set(s.map(String).filter(Boolean))] : []))
  } catch {
    return { ok: false, error: 'Something went wrong. Try again.' }
  }
  if (!sections.length) return { ok: false, error: 'Add at least one section.' }
  if (sections.length > MAX_SECTIONS) return { ok: false, error: `A test can have at most ${MAX_SECTIONS} sections.` }
  const empty = sections.findIndex((s) => !s.length)
  if (empty >= 0) return { ok: false, error: `Pick at least one topic in section ${empty + 1}, or remove it.` }
  const count = Number(form.get('count'))
  if (!Number.isInteger(count) || count < BUILT_MIN || count > BUILT_MAX) {
    return { ok: false, error: `Choose between ${BUILT_MIN} and ${BUILT_MAX} questions.` }
  }
  const title = String(form.get('title') ?? '').trim().slice(0, 200) || null
  const mode = form.get('mode') === 'timed' ? 'timed' : 'practice'
  if (mode === 'practice') return { ok: true, value: { sections, count, mode, durationSec: null, title } }
  const minutes = Number(form.get('minutes'))
  if (!Number.isFinite(minutes) || minutes < 1 || minutes > 300) {
    return { ok: false, error: 'Set a time limit between 1 and 300 minutes.' }
  }
  return { ok: true, value: { sections, count, mode, durationSec: Math.round(minutes * 60), title } }
}

/**
 * How many questions each section gets: an even split, capped by what each section has, with any spare share passed
 * on to the sections that have more. Mirrors create_built_test, for the preview.
 */
export function splitCount(total: number, available: number[]): number[] {
  const take = available.map(() => 0)
  let remaining = total
  for (;;) {
    const open = available.map((a, i) => i).filter((i) => take[i] < available[i])
    if (remaining <= 0 || open.length === 0) return take
    const share = Math.max(Math.floor(remaining / open.length), 1)
    for (const i of open) {
      const give = Math.min(share, available[i] - take[i], remaining)
      take[i] += give
      remaining -= give
      if (remaining === 0) break
    }
  }
}

// ---------------------------------------------------------------------------
// Syllabus picks: practice questions that live in the course tree (questions.topic_id), not in a book chapter.
// The builder lists them beside the books; their ids carry a "t:" prefix so a section can mix both kinds.
// ---------------------------------------------------------------------------
const TOPIC_PICK = 't:'

type PickNode = { id: string; name: string; ownQuestionCount: number; children: PickNode[] }
export type SyllabusGroup = {
  id: string
  title: string
  kind: 'syllabus'
  chapters: { id: string; number: number; title: string; questionCount: number }[]
}

/** A section's picks as create_built_test takes them. */
export function sectionPicks(ids: string[]): { chapter_ids: string[]; topic_ids: string[] } {
  return {
    chapter_ids: ids.filter((id) => !id.startsWith(TOPIC_PICK)),
    topic_ids: ids.filter((id) => id.startsWith(TOPIC_PICK)).map((id) => id.slice(TOPIC_PICK.length)),
  }
}

/**
 * One group per section of a subject (plus the subject itself when it has questions of its own), listing every node
 * under it that has practice questions of its own. A node gives only its own questions (create_built_test), so
 * nothing is counted twice. Deeper nodes are named by their path under the section ("Bihar › 1857").
 */
export function syllabusGroups(root: PickNode): SyllabusGroup[] {
  const picks = (n: PickNode, label: string[]): { id: string; title: string; questionCount: number }[] => [
    ...(n.ownQuestionCount > 0 ? [{ id: TOPIC_PICK + n.id, title: label.join(' › ') || n.name, questionCount: n.ownQuestionCount }] : []),
    ...n.children.flatMap((c) => picks(c, [...label, c.name])),
  ]
  const group = (n: PickNode, list: { id: string; title: string; questionCount: number }[]): SyllabusGroup => ({
    id: TOPIC_PICK + n.id,
    title: n.name,
    kind: 'syllabus',
    chapters: list.map((p, i) => ({ id: p.id, number: i + 1, title: p.title, questionCount: p.questionCount })),
  })
  const groups = root.children.map((c) => group(c, picks(c, [])))
  if (root.ownQuestionCount > 0) {
    groups.unshift(group(root, [{ id: TOPIC_PICK + root.id, title: root.name, questionCount: root.ownQuestionCount }]))
  }
  return groups.filter((g) => g.chapters.length > 0)
}
