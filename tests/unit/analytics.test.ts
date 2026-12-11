import { describe, expect, it } from 'vitest'
import { isTestType, practiceSize, rankSections, toStat, type SectionRow } from '@/lib/analytics'

const row = (name: string, answered: number, correct: number, group = 'Physics'): SectionRow => ({
  section_key: `t:${name}`,
  section_name: name,
  group_name: group,
  answered,
  correct,
  available: 100,
})

describe('rankSections', () => {
  it('puts the best accuracy in strongest and the worst first in weakest', () => {
    const r = rankSections([
      row('A', 10, 9),
      row('B', 10, 2),
      row('C', 10, 7),
      row('D', 10, 1),
      row('E', 10, 5),
      row('F', 10, 8),
      row('G', 10, 6),
    ])
    expect(r.strongest.map((s) => s.name)).toEqual(['A', 'F', 'C'])
    expect(r.weakest.map((s) => s.name)).toEqual(['D', 'B', 'E'])
  })

  it('leaves sections with fewer than 5 answers unranked', () => {
    const r = rankSections([row('A', 4, 4), row('B', 5, 1)])
    expect(r.ranked.map((s) => s.name)).toEqual(['B'])
    expect(r.building.map((s) => s.name)).toEqual(['A'])
  })

  it('never shows one section as both strongest and weakest', () => {
    expect(rankSections([row('A', 5, 5)])).toMatchObject({ strongest: [{ name: 'A' }], weakest: [] })
    const r = rankSections([row('A', 5, 5), row('B', 5, 1), row('C', 5, 3)])
    expect(r.strongest.map((s) => s.name)).toEqual(['A', 'C'])
    expect(r.weakest.map((s) => s.name)).toEqual(['B'])
  })

  it('breaks an accuracy tie by the number of answers', () => {
    const r = rankSections([row('A', 5, 4), row('B', 10, 8), row('C', 5, 0), row('D', 5, 0)])
    expect(r.ranked[0].name).toBe('B')
  })
})

describe('toStat', () => {
  it('drops a group that only repeats the name', () => {
    expect(toStat(row('General Science', 1, 1, 'General Science')).group).toBeNull()
    expect(toStat(row('Kinematics', 2, 1)).group).toBe('Physics')
    expect(toStat(row('Kinematics', 2, 1)).accuracy).toBe(0.5)
  })
})

describe('helpers', () => {
  it('knows the test types', () => {
    expect(isTestType('jee')).toBe(true)
    expect(isTestType('ssc')).toBe(true)
    expect(isTestType('neet')).toBe(false)
  })
  it('sizes the practice set at 20, or the whole section', () => {
    expect(practiceSize(250)).toBe(20)
    expect(practiceSize(7)).toBe(7)
  })
})
