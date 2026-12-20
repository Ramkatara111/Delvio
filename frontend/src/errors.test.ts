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

describe('errorMessage for setup problems', () => {
  it("shows the server's explanation when it is not set up (503)", () => {
    const detail = 'GEMINI_API_KEY is not set. Open .env and add a line like GEMINI_API_KEY=your-key.'
    expect(errorMessage(503, { detail })).toBe(detail)
  })
  it('still points to the logs for a real crash (500)', () => {
    expect(errorMessage(500, { detail: 'Internal Server Error' })).toContain('logs/')
  })
})

describe("the server isn't running (Vite's proxy answers 502)", () => {
  it('says to start the server, not to read the logs', () => {
    expect(errorMessage(502, {})).toContain('Start it with .\\agent serve')
    expect(errorMessage(504, {})).toContain('Is it running?')
    expect(errorMessage(500, {})).toContain('error 500')
  })
})

import { TUNNEL_HEADERS } from './api'

describe('calls get past the free tunnel\'s warning page (D-099)', () => {
  it('sends the header ngrok looks for', () => {
    expect(TUNNEL_HEADERS['ngrok-skip-browser-warning']).toBeTruthy()
  })
})
