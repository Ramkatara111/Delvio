import { describe, expect, it } from 'vitest'
import { cleanUsername, formProblem, passwordProblem, usernameProblem } from './login'

describe('the login form (9d)', () => {
  it('follows the server\'s username rules', () => {
    expect(cleanUsername('  Alice ')).toBe('alice')
    expect(usernameProblem('Alice_01')).toBeNull()
    expect(usernameProblem('al')).toContain('3 to 30')
    expect(usernameProblem('alice smith')).toContain('letters, digits')
    expect(usernameProblem('a'.repeat(31))).not.toBeNull()
  })

  it('follows the server\'s password rules', () => {
    expect(passwordProblem('short')).toContain('at least 8')
    expect(passwordProblem('long enough')).toBeNull()
    expect(passwordProblem('x'.repeat(201))).toContain('at most 200')
  })

  it('creating an account checks everything, and both passwords must match', () => {
    expect(formProblem('signup', 'al', 'long enough', 'long enough')).toContain('3 to 30')
    expect(formProblem('signup', 'alice', 'short', 'short')).toContain('at least 8')
    expect(formProblem('signup', 'alice', 'long enough', 'long enougH')).toContain("aren't the same")
    expect(formProblem('signup', 'alice', 'long enough', 'long enough')).toBeNull()
  })

  it('logging in only needs both boxes filled', () => {
    expect(formProblem('login', ' ', 'whatever', '')).not.toBeNull()
    expect(formProblem('login', 'alice', '', '')).not.toBeNull()
    expect(formProblem('login', 'old.name', 'short', '')).toBeNull() // the server decides
  })
})
