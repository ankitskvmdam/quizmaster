/**
 * Numerical answers (JEE-style "enter a number" questions). A question with no options takes a number; the database
 * compares answers as text (selected_key = correct_key), so the content push stores the correct answer in this
 * canonical form and the app puts a typed answer into it before saving (supabase/migrations/0020_numeric_answers.sql).
 */
export function canonicalNumber(input: string): string | null {
  const s = input.trim().replace(/,/g, '')
  const m = /^([+-]?)(\d*)(?:\.(\d*))?$/.exec(s)
  if (!m || (!m[2] && !m[3])) return null
  const whole = m[2].replace(/^0+(?=\d)/, '') || '0'
  const frac = (m[3] ?? '').replace(/0+$/, '')
  const body = frac ? `${whole}.${frac}` : whole
  return m[1] === '-' && body !== '0' ? `-${body}` : body
}

/** A question with no options is answered with a number. */
export function isNumerical(options: readonly unknown[]): boolean {
  return options.length === 0
}
