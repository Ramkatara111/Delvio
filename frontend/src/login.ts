// The login screen's rules (9d, D-094): the same as the server's (research_agent/accounts.py),
// so a mistake shows at once; the server checks everything again.

export type LoginMode = 'login' | 'signup'

export const PASSWORD_MIN = 8
export const PASSWORD_MAX = 200
const USERNAME_PATTERN = /^[a-z0-9_-]{3,30}$/

/** Usernames are compared in lower case, without spaces at the ends. */
export function cleanUsername(name: string): string {
  return name.trim().toLowerCase()
}

/** Why this username can't be used, or null. */
export function usernameProblem(name: string): string | null {
  return USERNAME_PATTERN.test(cleanUsername(name)) ? null : 'A username has 3 to 30 characters: letters, digits, - or _.'
}

/** Why this password can't be used, or null. */
export function passwordProblem(password: string): string | null {
  if (password.length < PASSWORD_MIN) return `A password needs at least ${PASSWORD_MIN} characters.`
  if (password.length > PASSWORD_MAX) return `A password can have at most ${PASSWORD_MAX} characters.`
  return null
}

/** What stops the form from being sent, or null. Logging in only needs both boxes filled:
 *  an old account must still be able to log in even if the rules change. */
export function formProblem(mode: LoginMode, username: string, password: string, repeat: string): string | null {
  if (mode === 'login') return cleanUsername(username) && password ? null : 'Type your username and password.'
  const problem = usernameProblem(username) ?? passwordProblem(password)
  if (problem) return problem
  return password === repeat ? null : "The two passwords aren't the same."
}
