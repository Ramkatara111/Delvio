import { describe, expect, it } from 'vitest'
import type { ProgressEvent } from './api'
import { buildTimeline, formatSeconds, summarize } from './progress'

function event(kind: ProgressEvent['kind'], stage: string, message: string, extra: Partial<ProgressEvent> = {}): ProgressEvent {
  const number = { plan: 1, research: 2, store: 3, report: 4 }[stage] ?? 0
  return { kind, stage, stage_number: number, stages: 4, message, step: 0, steps: 0, elapsed: 0, ...extra }
}

const EVENTS: ProgressEvent[] = [
  event('stage', 'plan', 'Planning: coffee'),
  event('stage', 'research', 'Researching 2 sub-questions', { steps: 2, elapsed: 4 }),
  event('step', 'research', 'Is coffee healthy?', { step: 1, steps: 2, elapsed: 4 }),
  event('detail', 'research', "searched 'coffee health': 5 results", { step: 1, steps: 2, elapsed: 6 }),
  event('detail', 'research', 'took 8 notes (news, reliability high)', { step: 1, steps: 2, elapsed: 12 }),
  event('step', 'research', 'Does coffee raise blood pressure?', { step: 2, steps: 2, elapsed: 30 }),
]

describe('buildTimeline', () => {
  it('groups details under the step before them', () => {
    const timeline = buildTimeline(EVENTS)
    expect(timeline.map((entry) => entry.title)).toEqual([
      'Planning: coffee',
      'Researching 2 sub-questions',
      'Question 1/2: Is coffee healthy?',
      'Question 2/2: Does coffee raise blood pressure?',
    ])
    expect(timeline[2].details).toEqual(["searched 'coffee health': 5 results", 'took 8 notes (news, reliability high)'])
  })

  it('keeps a detail that arrives before any stage', () => {
    expect(buildTimeline([event('detail', '', 'starting')])[0].title).toBe('starting')
  })

  it('calls report steps sections', () => {
    expect(buildTimeline([event('step', 'report', 'Is coffee healthy?', { step: 1, steps: 3 })])[0].title).toBe(
      'Section 1/3: Is coffee healthy?',
    )
  })
})

describe('summarize', () => {
  it('reports the current stage and step', () => {
    expect(summarize(EVENTS)).toEqual({
      stageLabel: 'Researching', stageNumber: 2, stages: 4, stepText: 'Question 2 of 2', percent: 44, elapsed: 30,
    })
  })

  it('is empty before any stage and moves forward stage by stage', () => {
    expect(summarize([])).toBeNull()
    expect(summarize([event('detail', '', 'x')])).toBeNull()
    expect(summarize([event('stage', 'plan', 'Planning')])?.percent).toBe(0)
    expect(summarize([event('stage', 'store', 'Saving')])?.percent).toBe(50)
    expect(summarize([event('step', 'report', 'last', { step: 2, steps: 2 })])?.percent).toBe(94)
  })
})

describe('formatSeconds', () => {
  it('shows seconds, then minutes', () => {
    expect(formatSeconds(4.4)).toBe('4 s')
    expect(formatSeconds(185)).toBe('3 min 05 s')
  })
})
