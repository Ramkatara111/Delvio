import { APP_NAME } from './brand'
import Logo from './components/Logo'
import SpaceBackground from './components/SpaceBackground'
import { useEffect, useRef, useState } from 'react'
import {
  API_URL,
  ApiError,
  getHealth,
  getLimits,
  getMe,
  getTopics,
  logOut,
  onLoggedOut,
  type DailyLimits,
  type Me,
  MAX_PAGES,
  MAX_QUESTIONS,
  type DeleteSummary,
  updateTopic,
  type ResearchLimits,
  type ResearchOffer,
  type TopicSummary,
} from './api'
import BottomComposer from './components/BottomComposer'
import ChatPage from './components/ChatPage'
import ConfirmDelete from './components/ConfirmDelete'
import LoginScreen from './components/LoginScreen'
import ReportView from './components/ReportView'
import ResearchPage from './components/ResearchPage'
import StartScreen from './components/StartScreen'
import Sidebar from './components/Sidebar'
import ThemeSwitch from './components/ThemeSwitch'
import TopicView from './components/TopicView'
import { closeAfterDelete, deletedMessage, readSidebarCollapsed, saveSidebarCollapsed } from './library'
import type { Mode } from './composer'
import { useChat } from './useChat'
import { useResearchJob } from './useResearchJob'
import { useTheme } from './useTheme'
import type { Theme } from './theme'

/** The connection check: is the agent's server reachable, and what has been researched? */
type Status =
  | { state: 'checking' }
  | { state: 'connected'; topics: TopicSummary[]; limits: ResearchLimits }
  | { state: 'offline'; message: string }

/** Ask the server whether it is up, and for the saved research. */
async function loadStatus(): Promise<Status> {
  try {
    const health = await getHealth()
    const limits = { maxQuestions: health.max_questions ?? MAX_QUESTIONS, maxPages: health.max_pages ?? MAX_PAGES }
    return { state: 'connected', topics: await getTopics(), limits }
  } catch (error) {
    return { state: 'offline', message: error instanceof Error ? error.message : String(error) }
  }
}

/** Who is using the page (9d, D-094): checking, nobody (the login screen), or a user. */
type Login = { state: 'checking' } | { state: 'out'; notice?: string } | { state: 'in'; me: Me | null }

/**
 * The website: the login screen until someone logs in, then their own research (9d, D-094).
 * Logging out (or a session that ends) removes the whole page below, so nothing of one
 * user's research or chat stays in the browser for the next one.
 */
export default function App() {
  const [theme, toggleTheme] = useTheme()
  const [login, setLogin] = useState<Login>({ state: 'checking' })

  useEffect(() => {
    let ignore = false
    getMe().then(
      (me) => !ignore && setLogin({ state: 'in', me }),
      (error) => {
        if (ignore) return
        if (error instanceof ApiError && error.status === 401) setLogin({ state: 'out' })
        else if (error instanceof ApiError && error.status === 404)
          setLogin({ state: 'out', notice: 'This server is older than accounts: restart .\\agent serve, then reload this page.' })
        else setLogin({ state: 'in', me: null }) // server unreachable: the page says so and keeps trying
      },
    )
    // Any later "Please log in." (the session expired or ended elsewhere) brings the login screen back.
    onLoggedOut(() => setLogin({ state: 'out', notice: 'Your session has ended. Please log in again.' }))
    return () => {
      ignore = true
      onLoggedOut(null)
    }
  }, [])

  async function logOutNow() {
    await logOut().catch(() => {}) // even if the server is unreachable, this page forgets the user
    setLogin({ state: 'out' })
  }

  // Dark mode draws on the space background (D-102); light mode keeps its plain page.
  const page =
    login.state === 'checking' ? (
      <div className="min-h-screen bg-slate-50 dark:bg-transparent" />
    ) : login.state === 'out' ? (
      <LoginScreen onLoggedIn={(me) => setLogin({ state: 'in', me })} theme={theme} onToggleTheme={toggleTheme} notice={login.notice} />
    ) : (
      <Workspace me={login.me} onLogOut={logOutNow} theme={theme} toggleTheme={toggleTheme} />
    )
  return (
    <>
      {theme === 'dark' && <SpaceBackground />}
      {page}
    </>
  )
}

interface WorkspaceProps {
  me: Me | null // null: not known yet (the server was unreachable)
  onLogOut: () => void
  theme: Theme
  toggleTheme: () => void
}

/** One logged-in user's page: the sidebar with their research, and the main area. */
function Workspace({ me, onLogOut, theme, toggleTheme }: WorkspaceProps) {
  const [status, setStatus] = useState<Status>({ state: 'checking' })

  // Each "Try again" click bumps this number, which runs the connection check again.
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    let ignore = false // set when the page moves on before the answer arrives
    loadStatus().then((result) => {
      if (!ignore) setStatus(result)
    })
    return () => {
      ignore = true
    }
  }, [attempt])

  // After the first connection, a quiet check now and then: if the server stops, the page keeps
  // everything it shows (chat, progress) and only warns, instead of switching to "Not connected".
  // Only while the page is visible, and when it becomes visible again: the public site's free
  // tunnel allows 20,000 requests a month for everyone (D-099, C-040).
  const [serverUp, setServerUp] = useState(true)
  const connected = status.state === 'connected'
  useEffect(() => {
    if (!connected) return
    const check = () => {
      if (document.hidden) return
      getHealth().then(
        () => setServerUp((wasUp) => {
          if (!wasUp) void loadStatus().then(setStatus) // back again: refresh the saved research
          return true
        }),
        () => setServerUp(false),
      )
    }
    const timer = setInterval(check, HEARTBEAT_SECONDS * 1000)
    document.addEventListener('visibilitychange', check)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', check)
    }
  }, [connected])

  // What is open over the main area: a saved research (from the sidebar) and/or a report.
  // A report shows over its topic, so Back from the report returns to the topic. (Plain state, no router: D-070.)
  const [openTopic, setOpenTopic] = useState<string | null>(null)
  const [openReport, setOpenReport] = useState<string | null>(null)

  // The input box's Research | Ask switch (9e: replaces the old tabs).
  const [mode, setMode] = useState<Mode>('research')
  // Which page the main area shows: what was last sent (research or chat). Separate from the
  // switch in the input box, so flipping it under a report doesn't make the report vanish.
  const [shown, setShown] = useState<Mode>('research')

  // The research job and the conversation live here, so the start screen can begin
  // either one and the chat's offer can start research. When a job ends, the
  // saved-research list is reloaded (new research appears at once).
  const research = useResearchJob(() => void loadStatus().then(setStatus))
  const chat = useChat()
  const researchBusy = research.starting || research.job?.status === 'queued' || research.job?.status === 'running'

  // What the user has left today (D-096): loaded at the start, and again after each
  // research starts and each answer arrives (not while waiting: the server may not
  // have counted the question yet). null: no limits; undefined: not known.
  const [allowance, setAllowance] = useState<DailyLimits | null | undefined>(undefined)
  const jobId = research.job?.id
  const waiting = chat.waiting
  useEffect(() => {
    if (waiting) return
    getLimits().then(setAllowance, () => {}) // an older server has no /api/limits: show nothing
  }, [jobId, waiting])

  /** The chat's "Research it" button: the click is the user's yes (D-061). */
  function researchOffer(offer: ResearchOffer) {
    showMode('research')
    void research.start(offer.topic, offer.questions, offer.pages)
  }

  /** Show the main area in this mode, closing any open research or report. */
  function showMode(name: Mode) {
    setMode(name)
    setShown(name)
    setOpenTopic(null)
    setOpenReport(null)
  }

  // Deleting a saved research (9b): the dialog asks first; afterwards the deleted
  // research and its report close, and the list is loaded again.
  const [deleting, setDeleting] = useState<TopicSummary | null>(null)
  // A one-line message above the page after deleting or pinning (red if it failed).
  const [notice, setNotice] = useState<{ text: string; failed: boolean } | null>(null)

  /** Rename (D-085): saved on the server, then the list is loaded again. Throws if the
   *  server refuses, so the rename box can stay open and say why. */
  async function renameTopic(topic: TopicSummary, title: string) {
    await updateTopic(topic.name, { title })
    setStatus(await loadStatus())
  }

  /** Pin or unpin (D-085), saved on the server; the list comes back with pinned research first. */
  async function togglePin(topic: TopicSummary) {
    try {
      await updateTopic(topic.name, { pinned: !topic.pinned })
      setNotice(null)
      setStatus(await loadStatus())
    } catch (error) {
      const what = topic.pinned ? 'Not unpinned' : 'Not pinned'
      setNotice({ text: `${what}: ${error instanceof Error ? error.message : String(error)}`, failed: true })
    }
  }

  function afterDelete(done: DeleteSummary) {
    const close = closeAfterDelete(done.name, openTopic, openReport)
    if (close.closeTopic) setOpenTopic(null)
    if (close.closeReport) setOpenReport(null)
    setDeleting(null)
    setNotice({ text: deletedMessage({ ...done, topic: deleting?.title ?? done.topic }), failed: false }) // the name it was shown with
    void loadStatus().then(setStatus)
  }

  // The sidebar folded to a thin strip, remembered in the browser (9e).
  const [collapsed, setCollapsed] = useState(() => readSidebarCollapsed(window.localStorage))
  function toggleCollapsed() {
    setCollapsed((was) => {
      saveSidebarCollapsed(window.localStorage, !was)
      return !was
    })
  }

  // Phones: the sidebar is hidden and slides in over the page with the ☰ button (9e).
  const [drawerOpen, setDrawerOpen] = useState(false)
  const menuButton = useRef<HTMLButtonElement>(null)
  function closeDrawer() {
    setDrawerOpen(false)
    menuButton.current?.focus() // back to the ☰ button (only visible on phones)
  }
  // While it is open: Escape closes it, and the page behind doesn't scroll.
  useEffect(() => {
    if (!drawerOpen) return
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && !document.querySelector('[popover]:popover-open, dialog[open]')) closeDrawer()
    }
    document.addEventListener('keydown', onKey)
    const overflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = overflow
    }
  }, [drawerOpen])

  /** "+ New research": back to the empty research start. A running research keeps going
   *  (its progress stays on the Research page); a finished one is cleared. */
  function newResearch() {
    showMode('research')
    setNotice(null)
    const running = research.job && !['done', 'failed'].includes(research.job.status)
    if (!running) research.reset()
  }

  function retry() {
    setStatus({ state: 'checking' })
    setAttempt((n) => n + 1)
  }

  // The input box's settings, the same on the start screen and at the bottom of the chat.
  const onStartScreen =
    !openTopic && !openReport && !(shown === 'research' && research.job) && !(shown === 'ask' && chat.messages.length > 0)
  const composer = {
    mode,
    // On the start screen the switch also picks the page (e.g. back to a conversation);
    // under a research, a report or a chat it only changes what the next send does.
    onModeChange: (name: Mode) => {
      setMode(name)
      if (onStartScreen) setShown(name)
    },
    onResearch: (topic: string, questions: number, pages: number) => {
      showMode('research')
      void research.start(topic, questions, pages)
    },
    onAsk: (question: string, image?: File) => {
      showMode('ask')
      void chat.send(question, image)
    },
    limits: status.state === 'connected' ? status.limits : undefined,
    researchBusy,
    askBusy: chat.waiting,
    allowance,
  }

  const sidebarMessage =
    status.state === 'checking' ? "Connecting to the agent's server…" : status.state === 'offline' ? 'Not connected.' : undefined

  return (
    // The window itself never scrolls (C-042): the sidebar, and beside it a column with the
    // page's own scrolling area and, under some pages, the input box's strip below it.
    <div className="relative z-10 h-dvh overflow-hidden bg-slate-50 text-slate-800 dark:bg-transparent dark:text-slate-200 md:flex">
      {/* Keyboard users: the first Tab stop jumps past the sidebar's list (hidden until focused). */}
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-md focus:bg-violet-600 focus:px-3 focus:py-2 focus:text-sm focus:font-medium focus:text-white"
      >
        Skip to the main area
      </a>
      <Sidebar
        topics={status.state === 'connected' ? status.topics : []}
        message={sidebarMessage}
        selected={openTopic}
        onSelect={(name) => {
          setOpenTopic(name)
          setOpenReport(null)
        }}
        onDelete={setDeleting}
        onRename={renameTopic}
        onTogglePin={togglePin}
        onNewResearch={newResearch}
        collapsed={collapsed}
        onToggleCollapsed={toggleCollapsed}
        mobileOpen={drawerOpen}
        onMobileClose={closeDrawer}
        footer={
          <>
            <ThemeSwitch theme={theme} onToggle={toggleTheme} />
            <StatusBadge state={status.state === 'connected' && !serverUp ? 'offline' : status.state} compact={collapsed} />
            <AccountButton me={me} onLogOut={onLogOut} compact={collapsed} />
          </>
        }
      />

      {/* Phones: a dim layer behind the open sidebar; a tap on it closes the sidebar. */}
      {drawerOpen && <div className="fixed inset-0 z-30 bg-black/40 md:hidden" onClick={closeDrawer} aria-hidden="true" />}

      <div className="flex h-full min-w-0 flex-1 flex-col">
        {/* Phones: a slim bar with the ☰ button that opens the sidebar. */}
        <div className="z-20 flex shrink-0 items-center gap-2 border-b border-slate-200 bg-white/95 px-3 py-2 glass md:hidden">
          <button
            ref={menuButton}
            type="button"
            onClick={() => setDrawerOpen(true)}
            aria-label="Open the sidebar"
            aria-expanded={drawerOpen}
            aria-controls="sidebar"
            className="rounded-md p-1.5 text-slate-800 hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            <span aria-hidden="true" className="block h-5 w-5 text-center text-xl leading-5">☰</span>
          </button>
          <span className="flex items-center gap-2 font-semibold">
            <Logo className="h-6 w-6" />
            {APP_NAME}
          </span>
        </div>
        <div id="page-scroll" className="min-h-0 flex-1 overflow-y-auto">
        <main id="main" tabIndex={-1} className="mx-auto max-w-5xl px-6 py-6 focus:outline-none">
          {status.state === 'checking' && <p className="text-slate-500 dark:text-slate-400">Connecting to the agent's server…</p>}

          {status.state === 'offline' && (
            <div className="rounded-lg border border-red-200 dark:border-red-900 bg-red-50 dark:bg-red-950/40 p-4 text-red-800 dark:text-red-300">
              <p className="font-medium">Not connected</p>
              <p className="mt-1 text-sm">{status.message}</p>
              <button
                onClick={retry}
                className="mt-3 rounded-md bg-red-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-red-700"
              >
                Try again
              </button>
            </div>
          )}

          {status.state === 'connected' && !serverUp && (
            <p className="mb-4 rounded-md border border-red-200 dark:border-red-900 bg-red-50 dark:bg-red-950/40 px-3 py-2 text-sm text-red-800 dark:text-red-300">
              The agent's server stopped answering. Start it again with <code>.\agent serve</code>: this page keeps what it
              shows and reconnects by itself.
            </p>
          )}

          {notice && (
            <p
              role={notice.failed ? 'alert' : 'status'}
              className={`mb-4 flex items-start justify-between gap-3 rounded-md border px-3 py-2 text-sm ${notice.failed ? 'border-red-200 bg-red-50 text-red-800 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300' : 'border-green-200 bg-green-50 text-green-900 dark:border-green-900 dark:bg-green-950/40 dark:text-green-200'}`}
            >
              <span>{notice.text}</span>
              <button onClick={() => setNotice(null)} aria-label="Close this message" className="shrink-0 font-medium">
                ✕
              </button>
            </p>
          )}

          {deleting && <ConfirmDelete topic={deleting} onDeleted={afterDelete} onClose={() => setDeleting(null)} />}

          {status.state === 'connected' && (
            <div className="min-w-0">
              {(openTopic || openReport) && (
                <>
                {openReport && (
                  <ReportView name={openReport} onBack={() => setOpenReport(null)} backLabel={openTopic ? 'Back to the research' : 'Back'} />
                )}
                {openTopic && !openReport && (
                  // A new key after a rename makes the details load again, with the new name.
                  <TopicView key={`${openTopic}|${status.topics.find((t) => t.name === openTopic)?.title}`} name={openTopic} onOpenReport={setOpenReport} />
                )}
                </>
              )}

              {!openTopic && !openReport && (
                shown === 'research' && research.job ? (
                  <ResearchPage research={research} />
                ) : shown === 'ask' && chat.messages.length > 0 ? (
                  <ChatPage chat={chat} onResearch={researchOffer} />
                ) : (
                  <>
                    {/* A research that couldn't start (e.g. one is already running) says why here. */}
                    {mode === 'research' && research.error && (
                      <p className="rounded-md border border-amber-200 dark:border-amber-900 bg-amber-50 dark:bg-amber-950/40 px-3 py-2 text-sm text-amber-900 dark:text-amber-200">{research.error}</p>
                    )}
                    <StartScreen {...composer} hasResearch={status.topics.length > 0} />
                  </>
                )
              )}
            </div>
          )}
        </main>
        </div>
        {/* Under a research, a report, a saved research or the chat: the input box in its own
            strip, so the page above ends at its top edge and is never covered (D-100, C-042). */}
        {status.state === 'connected' && !onStartScreen && (
          <BottomComposer {...composer} placeholder={shown === 'ask' && !openTopic && !openReport ? 'Ask a follow-up…' : undefined} />
        )}
      </div>
    </div>
  )
}

const HEARTBEAT_SECONDS = 120 // 30 checks an hour per open, visible page (was 15 s: C-040)

/** The server's status. `compact` (in the folded sidebar): a coloured dot, with the words for screen readers. */
function StatusBadge({ state, compact = false }: { state: Status['state']; compact?: boolean }) {
  const look = {
    checking: 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-400',
    connected: 'bg-green-100 dark:bg-green-900/40 text-green-800 dark:text-green-300',
    offline: 'bg-red-100 dark:bg-red-900/40 text-red-800 dark:text-red-300',
  }[state]
  const words = state === 'connected' ? 'server connected' : state === 'offline' ? 'server offline' : 'checking…'
  if (compact) {
    return (
      <span className={`block h-3 w-3 rounded-full ${look}`} title={`${words} (${API_URL})`} role="status" aria-label={words}>
        <span className="block h-full w-full rounded-full bg-current opacity-60" />
      </span>
    )
  }
  return (
    <span className={`whitespace-nowrap rounded-full px-3 py-1 text-xs font-medium ${look}`} title={API_URL}>
      {words}
    </span>
  )
}

/** The sidebar's bottom: who is logged in, and Log out (9d). */
function AccountButton({ me, onLogOut, compact }: { me: Me | null; onLogOut: () => void; compact: boolean }) {
  const label = me ? `Log out (${me.username})` : 'Log out'
  return (
    <button
      type="button"
      onClick={onLogOut}
      title={label}
      aria-label={label}
      className={`flex min-w-0 items-center gap-2 rounded-md px-2 py-1 text-sm text-slate-700 hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800 ${compact ? '' : 'w-full'}`}
    >
      <svg viewBox="0 0 24 24" className="h-4 w-4 shrink-0" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
        <path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 17l-5-5 5-5M5 12h11" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      {!compact && (
        <span className="truncate">
          {me ? <><span className="font-medium">{me.username}</span> · </> : null}Log out
        </span>
      )}
    </button>
  )
}
