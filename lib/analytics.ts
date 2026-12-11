/**
 * Analytics: a person's strongest and weakest sections for one test type, from every answer they have given (see
 * supabase/migrations/0021_analytics.sql for what a section is for each type).
 */

export const TEST_TYPES = [
  { slug: 'jee', name: 'JEE', sections: 'chapters' },
  { slug: 'bpsc', name: 'BPSC', sections: 'topics' },
  { slug: 'ssc', name: 'SSC', sections: 'topics and paper sections' },
  { slug: 'rrb', name: 'RRB NTPC', sections: 'topics and paper sections' },
] as const

export type TestType = (typeof TEST_TYPES)[number]['slug']

export function isTestType(value: unknown): value is TestType {
  return TEST_TYPES.some((t) => t.slug === value)
}

/** A section is ranked once it has this many answers; fewer say little. */
export const MIN_ANSWERS = 5
/** How many sections each of strongest and weakest shows. */
export const SHOWN = 3
/** The one-click practice set: this many questions, untimed. */
export const PRACTICE_COUNT = 20

export type SectionRow = {
  section_key: string
  section_name: string
  group_name: string
  answered: number
  correct: number
  available: number
}

export type SectionStat = {
  key: string
  name: string
  /** The subject or area it sits in (Physics, History); null when it is the same as the name. */
  group: string | null
  answered: number
  correct: number
  available: number
  /** correct / answered, 0 to 1. */
  accuracy: number
}

export function toStat(r: SectionRow): SectionStat {
  return {
    key: r.section_key,
    name: r.section_name,
    group: r.group_name && r.group_name !== r.section_name ? r.group_name : null,
    answered: r.answered,
    correct: r.correct,
    available: r.available,
    accuracy: r.answered > 0 ? r.correct / r.answered : 0,
  }
}

/** Best first: higher accuracy, then more answers (the surer result). */
function byStrength(a: SectionStat, b: SectionStat) {
  return b.accuracy - a.accuracy || b.answered - a.answered || a.name.localeCompare(b.name)
}

/**
 * Sections with enough answers, best first; the strongest and weakest few (never the same section in both: with
 * fewer than 2 × SHOWN ranked sections the top half is strongest and the rest weakest); and the sections that need
 * more answers before they are ranked.
 */
export function rankSections(rows: SectionRow[]): {
  ranked: SectionStat[]
  strongest: SectionStat[]
  weakest: SectionStat[]
  building: SectionStat[]
} {
  const stats = rows.map(toStat)
  const ranked = stats.filter((s) => s.answered >= MIN_ANSWERS).sort(byStrength)
  const building = stats.filter((s) => s.answered < MIN_ANSWERS).sort((a, b) => b.answered - a.answered || a.name.localeCompare(b.name))
  const top = Math.min(SHOWN, Math.ceil(ranked.length / 2))
  const strongest = ranked.slice(0, top)
  const weakest = ranked.slice(top).reverse().slice(0, SHOWN)
  return { ranked, strongest, weakest, building }
}

/** How many questions the practice button gives: the set size, or the whole section when it is smaller. */
export function practiceSize(available: number): number {
  return Math.min(PRACTICE_COUNT, available)
}
