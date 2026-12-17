import { describe, expect, it } from 'vitest'
import { errorMessage } from './api'
import { runningJob } from './progress'

describe('errorMessage', () => {
  it('words server errors for people', () => {
    expect(errorMessage(409, { detail: "research on 'Wind' is still running (job ab12)" })).toBe(
      "Only one research can run at a time. Research on 'Wind' is still running (job ab12)",
    )
    expect(errorMessage(404, { detail: "no saved report 'x'" })).toBe("No saved report 'x'")
    expect(errorMessage(500, {})).toContain('error 500')
    expect(errorMessage(418, {})).toBe('The server answered with error 418.')
  })

  it("turns FastAPI's input checks into one line", () => {
    const detail = [{ loc: ['body', 'topic'], msg: 'String should have at least 3 characters' }]
    expect(errorMessage(422, { detail })).toBe('topic: String should have at least 3 characters')
  })
})

describe('runningJob', () => {
  it('finds the job the server is still working on', () => {
    expect(runningJob([{ status: 'done' }, { status: 'running', id: 'b' }])).toEqual({ status: 'running', id: 'b' })
    expect(runningJob([{ status: 'queued' }])).toEqual({ status: 'queued' })
    expect(runningJob([{ status: 'failed' }])).toBeNull()
    expect(runningJob([])).toBeNull()
  })
})
