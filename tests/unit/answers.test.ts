import { describe, expect, it } from 'vitest'
import { canonicalNumber, isNumerical } from '@/lib/answers'

describe('canonicalNumber', () => {
  it('writes a number one way: no leading zeros, no trailing fractional zeros, no plus sign', () => {
    expect(canonicalNumber('500')).toBe('500')
    expect(canonicalNumber(' 0500 ')).toBe('500')
    expect(canonicalNumber('+12')).toBe('12')
    expect(canonicalNumber('2.50')).toBe('2.5')
    expect(canonicalNumber('3.000')).toBe('3')
    expect(canonicalNumber('.5')).toBe('0.5')
    expect(canonicalNumber('-0.0')).toBe('0')
    expect(canonicalNumber('-7.10')).toBe('-7.1')
    expect(canonicalNumber('1,333')).toBe('1333')
  })
  it('refuses anything that is not a plain decimal number', () => {
    for (const s of ['', ' ', 'abc', '1e3', '1.2.3', '--1', '5-', '1/2', '.', '-']) expect(canonicalNumber(s)).toBeNull()
  })
})

describe('isNumerical', () => {
  it('is a question with no options', () => {
    expect(isNumerical([])).toBe(true)
    expect(isNumerical([{ key: 'A' }])).toBe(false)
  })
})
