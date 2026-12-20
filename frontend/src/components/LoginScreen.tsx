import { APP_NAME, TAGLINE } from '../brand'
import Logo from './Logo'
import { useState, type FormEvent } from 'react'
import { logIn, signUp, type Me } from '../api'
import { cleanUsername, formProblem, PASSWORD_MIN, type LoginMode } from '../login'
import type { Theme } from '../theme'
import ThemeSwitch from './ThemeSwitch'

interface Props {
  onLoggedIn: (me: Me) => void
  theme: Theme
  onToggleTheme: () => void
  notice?: string // e.g. "Your session ended" or "the server is too old"
}

/**
 * Log in or create an account (9d, D-094): a username and a password, no email.
 * The password goes to the server only (which keeps a slow, salted hash of it);
 * the page never stores it. The browser's password manager can fill and save it
 * (autocomplete="current-password" / "new-password").
 */
export default function LoginScreen({ onLoggedIn, theme, onToggleTheme, notice }: Props) {
  const [mode, setMode] = useState<LoginMode>('login')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [repeat, setRepeat] = useState('')
  const [problem, setProblem] = useState('')
  const [sending, setSending] = useState(false)
  const signup = mode === 'signup'

  function switchMode(next: LoginMode) {
    setMode(next)
    setProblem('')
    setPassword('')
    setRepeat('')
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    const why = formProblem(mode, username, password, repeat)
    if (why) {
      setProblem(why)
      return
    }
    setSending(true)
    setProblem('')
    try {
      const me = await (signup ? signUp : logIn)(cleanUsername(username), password)
      setPassword('')
      setRepeat('')
      onLoggedIn(me)
    } catch (error) {
      setProblem(error instanceof Error ? error.message : String(error))
    } finally {
      setSending(false)
    }
  }

  const field =
    'mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100'
  const tab = (active: boolean) =>
    `flex-1 rounded-md px-3 py-1.5 text-sm font-medium ${
      active
        ? 'bg-white text-slate-900 shadow-sm dark:bg-slate-700 dark:text-slate-100'
        : 'text-slate-600 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white'
    }`

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-10 dark:bg-slate-900">
      <div className="absolute right-4 top-4">
        <ThemeSwitch theme={theme} onToggle={onToggleTheme} />
      </div>
      <main className="w-full max-w-sm">
        <h1 className="flex items-center justify-center gap-2 text-2xl font-semibold text-slate-900 dark:text-slate-100">
          <Logo className="h-9 w-9" />
          {APP_NAME}
        </h1>
        <p className="mt-1 text-center text-sm text-slate-600 dark:text-slate-300">{TAGLINE}</p>
        <p className="mt-4 text-center text-sm text-slate-600 dark:text-slate-300">
          {signup ? 'Create an account to keep your own research.' : 'Log in to see your research.'}
        </p>

        {notice && (
          <p role="status" className="mt-4 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100">
            {notice}
          </p>
        )}

        <div className="mt-6 flex gap-1 rounded-lg bg-slate-200 p-1 dark:bg-slate-800" role="group" aria-label="Log in or create an account">
          <button type="button" className={tab(!signup)} aria-pressed={!signup} onClick={() => switchMode('login')}>
            Log in
          </button>
          <button type="button" className={tab(signup)} aria-pressed={signup} onClick={() => switchMode('signup')}>
            Create account
          </button>
        </div>

        <form onSubmit={submit} noValidate className="mt-4 space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-700 dark:bg-slate-900">
          <label className="block text-sm font-medium text-slate-700 dark:text-slate-200">
            Username
            <input
              className={field}
              name="username"
              autoComplete="username"
              autoCapitalize="none"
              spellCheck={false}
              required
              value={username}
              onChange={(event) => setUsername(event.target.value)}
            />
            {signup && <span className="mt-1 block text-xs font-normal text-slate-600 dark:text-slate-400">3–30 letters, digits, - or _</span>}
          </label>
          <label className="block text-sm font-medium text-slate-700 dark:text-slate-200">
            Password
            <input
              className={field}
              type="password"
              name="password"
              autoComplete={signup ? 'new-password' : 'current-password'}
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
            {signup && <span className="mt-1 block text-xs font-normal text-slate-600 dark:text-slate-400">At least {PASSWORD_MIN} characters</span>}
          </label>
          {signup && (
            <label className="block text-sm font-medium text-slate-700 dark:text-slate-200">
              Password again
              <input
                className={field}
                type="password"
                name="repeat"
                autoComplete="new-password"
                required
                value={repeat}
                onChange={(event) => setRepeat(event.target.value)}
              />
            </label>
          )}

          {problem && (
            <p role="alert" className="text-sm text-red-700 dark:text-red-300">
              {problem}
            </p>
          )}

          <button
            type="submit"
            disabled={sending}
            className="w-full rounded-lg bg-blue-600 px-4 py-2 font-medium text-white hover:bg-blue-700 disabled:opacity-60"
          >
            {sending ? 'One moment…' : signup ? 'Create account' : 'Log in'}
          </button>
        </form>

        <p className="mt-4 text-center text-xs text-slate-600 dark:text-slate-400">
          {signup
            ? 'No email is needed, so there is no "forgot password" link: if you forget it, the site\'s owner can reset it.'
            : 'Forgot your password? The site\'s owner can reset it.'}
        </p>
        <PrivacyNote />
      </main>
    </div>
  )
}

/** What happens to what you type (D-098): shown before anyone signs up. */
export function PrivacyNote() {
  return (
    <details className="mt-6 rounded-md border border-slate-200 px-3 py-2 text-xs text-slate-600 dark:border-slate-700 dark:text-slate-400">
      <summary className="cursor-pointer font-medium text-slate-700 dark:text-slate-300">Privacy: what happens to what you type</summary>
      <ul className="mt-2 list-disc space-y-1 pl-4">
        <li>Your username and a scrambled form of your password (never the password itself) are kept on this site's computer.</li>
        <li>Your research and questions are kept in your own space; other users can't see them. You can delete your research.</li>
        <li>Topics, questions and the web pages read are sent to Google's Gemini (free tier, which Google may use to improve its products) and searches to Tavily.</li>
        <li>A photo you ask about goes to Gemini once and is not saved. Voice input is handled by your browser (Chrome sends the audio to Google).</li>
        <li>Each account can start 2 researches and ask 30 questions a day, so the free quota lasts for everyone.</li>
      </ul>
    </details>
  )
}

