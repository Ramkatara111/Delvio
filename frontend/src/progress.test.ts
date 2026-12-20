import { describe, expect, it } from 'vitest'
import { splitLines, type ProgressEvent, type WaitInfo } from './api'
import { buildTimeline, currentWait, formatSeconds, summarize, waitText } from './progress'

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

// --- Waiting for a busy Gemini (9c) ---

const WAIT: WaitInfo = {
  reason: 'Gemini is busy',
  seconds: 20,
  attempt: 'try 2 of 3',
  until: 1000,
  message: 'Gemini is busy, waiting… retrying in 20 s (try 2 of 3)',
}

describe('waiting for Gemini', () => {
  it('counts down to the next try, then says it is trying again', () => {
    expect(waitText(WAIT, 980)).toBe('Gemini is busy, waiting… retrying in 20 s (try 2 of 3)')
    expect(waitText(WAIT, 993.4)).toBe('Gemini is busy, waiting… retrying in 7 s (try 2 of 3)')
    expect(waitText(WAIT, 1000)).toBe('Gemini is busy: trying again now (try 2 of 3)…')
  })
  it('is shown only while the latest event is a wait', () => {
    const waiting = [...EVENTS, event('wait', 'research', WAIT.message, { step: 2, steps: 2, wait: WAIT })]
    expect(currentWait(waiting)).toEqual(WAIT)
    expect(currentWait([...waiting, event('detail', 'research', 'took 5 notes')])).toBeNull()
    expect(currentWait(EVENTS)).toBeNull()
  })
  it('keeps waits in the timeline as details of their step, and the stage summary unchanged', () => {
    const waiting = [...EVENTS, event('wait', 'research', WAIT.message, { step: 2, steps: 2, elapsed: 40, wait: WAIT })]
    const timeline = buildTimeline(waiting)
    expect(timeline[timeline.length - 1].details).toEqual([WAIT.message])
    expect(summarize(waiting)?.stepText).toBe('Question 2 of 2')
  })
})

describe('streamed replies', () => {
  it('are split into whole lines, keeping an unfinished line for later', () => {
    expect(splitLines('{"a":1}\n{"b":2}\n{"c"')).toEqual({ lines: ['{"a":1}', '{"b":2}'], rest: '{"c"' })
    expect(splitLines('{"a":1}\n')).toEqual({ lines: ['{"a":1}'], rest: '' })
    expect(splitLines('')).toEqual({ lines: [], rest: '' })
  })
})

import { liveElapsed } from './progress'

describe('the clock keeps going between messages (C-041)', () => {
  it('adds the seconds since the last message while the job runs', () => {
    expect(liveElapsed(107, 1000, 1063, true)).toBe(170)
  })
  it('stops at the last message once the job has finished', () => {
    expect(liveElapsed(107, 1000, 1063, false)).toBe(107)
  })
  it('never goes backwards if the page clock jumps', () => {
    expect(liveElapsed(107, 1000, 990, true)).toBe(107)
  })
})

