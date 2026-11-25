import { describe, expect, it } from 'vitest'
import { draftFingerprint } from '../components/ai/AIParts'

describe('draftFingerprint (AI suggestion staleness)', () => {
  const base = { title: 'Login fails', description: 'Returns 401 after reset', steps_to_reproduce: '', expected_result: '', actual_result: '', environment: '' }

  it('ignores surrounding whitespace, so re-typing the same text does not mark suggestions stale', () => {
    expect(draftFingerprint({ ...base, title: '  Login fails ' })).toBe(draftFingerprint(base))
  })
  it('changes when any analysed field changes', () => {
    for (const k of Object.keys(base) as (keyof typeof base)[]) {
      expect(draftFingerprint({ ...base, [k]: `${base[k]} x` }), k).not.toBe(draftFingerprint(base))
    }
  })
  it('does not confuse text moved between fields', () => {
    expect(draftFingerprint({ ...base, title: 'ab', description: 'c' })).not.toBe(draftFingerprint({ ...base, title: 'a', description: 'bc' }))
  })
})
