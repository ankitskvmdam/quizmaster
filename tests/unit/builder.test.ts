import { describe, expect, it } from 'vitest'
import { defaultMinutes, parseBuiltTest, sectionPicks, splitCount, syllabusGroups } from '@/lib/builder'
import type { TreeNode } from '@/lib/courses/tree'

const form = (entries: [string, string][]) => {
  const f = new FormData()
  for (const [k, v] of entries) f.append(k, v)
  return f
}

describe('defaultMinutes', () => {
  it('gives 1.2 minutes a question, rounded up', () => {
    expect(defaultMinutes(10)).toBe(12)
    expect(defaultMinutes(20)).toBe(24)
    expect(defaultMinutes(30)).toBe(36)
  })
})

describe('parseBuiltTest', () => {
  const sections = (v: unknown) => ['sections', JSON.stringify(v)] as [string, string]
  it('reads sections, count, mode, minutes and name', () => {
    const r = parseBuiltTest(form([sections([['a', 'b', 'a'], ['c']]), ['count', '37'], ['mode', 'timed'], ['minutes', '45'], ['title', '  Mix  ']]))
    expect(r).toEqual({ ok: true, value: { sections: [['a', 'b'], ['c']], count: 37, mode: 'timed', durationSec: 2700, title: 'Mix' } })
  })
  it('has no time limit in practice mode and no name when left blank', () => {
    const r = parseBuiltTest(form([sections([['a']]), ['count', '10'], ['mode', 'practice'], ['minutes', '5'], ['title', ' ']]))
    expect(r).toEqual({ ok: true, value: { sections: [['a']], count: 10, mode: 'practice', durationSec: null, title: null } })
  })
  it('needs a topic in every section, at most ten sections, and 5 to 150 questions', () => {
    expect(parseBuiltTest(form([sections([['a'], []]), ['count', '10']]))).toEqual({ ok: false, error: 'Pick at least one topic in section 2, or remove it.' })
    expect(parseBuiltTest(form([sections(Array.from({ length: 11 }, () => ['a'])), ['count', '10']])).ok).toBe(false)
    expect(parseBuiltTest(form([sections([['a']]), ['count', '4']])).ok).toBe(false)
    expect(parseBuiltTest(form([sections([['a']]), ['count', '151']])).ok).toBe(false)
  })
})

describe('splitCount', () => {
  it('splits evenly, the first sections taking the remainder', () => {
    expect(splitCount(20, [100, 100, 100])).toEqual([7, 7, 6])
  })
  it("passes a small section's spare share to the others", () => {
    expect(splitCount(10, [20, 3])).toEqual([7, 3])
  })
  it('stops at what the sections have', () => {
    expect(splitCount(50, [4, 6])).toEqual([4, 6])
  })
})

describe('sectionPicks', () => {
  it('sends book chapters as chapter_ids and syllabus picks as topic_ids', () => {
    expect(sectionPicks(['c1', 't:n1', 'c2', 't:n2'])).toEqual({ chapter_ids: ['c1', 'c2'], topic_ids: ['n1', 'n2'] })
    expect(sectionPicks(['c1'])).toEqual({ chapter_ids: ['c1'], topic_ids: [] })
  })
})

describe('syllabusGroups', () => {
  const node = (id: string, name: string, own: number, children: TreeNode[] = []) =>
    ({ id, name, ownQuestionCount: own, children }) as unknown as TreeNode
  it('makes one group per section, listing every node with questions of its own', () => {
    const root = node('phy', 'Physics', 0, [
      node('mech', 'Mechanics', 0, [node('kin', 'Kinematics', 12), node('empty', 'Empty', 0), node('wpe', 'Work and energy', 7)]),
      node('opt', 'Optics', 4),
      node('none', 'Nothing here', 0),
    ])
    expect(syllabusGroups(root)).toEqual([
      { id: 't:mech', title: 'Mechanics', kind: 'syllabus', chapters: [
        { id: 't:kin', number: 1, title: 'Kinematics', questionCount: 12 },
        { id: 't:wpe', number: 2, title: 'Work and energy', questionCount: 7 },
      ] },
      { id: 't:opt', title: 'Optics', kind: 'syllabus', chapters: [{ id: 't:opt', number: 1, title: 'Optics', questionCount: 4 }] },
    ])
  })
  it('names deeper nodes by their path under the section, and keeps questions on the subject itself', () => {
    const root = node('gs', 'History', 3, [node('mod', 'Modern', 2, [node('bihar', 'Bihar', 0, [node('1857', '1857', 5)])])])
    expect(syllabusGroups(root).map((g) => [g.title, g.chapters.map((c) => c.title)])).toEqual([
      ['History', ['History']],
      ['Modern', ['Modern', 'Bihar › 1857']],
    ])
  })
})
