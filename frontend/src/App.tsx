import { useEffect, useState } from 'react'
import {
  API_URL,
  getHealth,
  getTopics,
  MAX_PAGES,
  MAX_QUESTIONS,
  type DeleteSummary,
  updateTopic,
  type ResearchLimits,
  type ResearchOffer,
  type TopicSummary,
} from './api'
import ChatPage from './components/ChatPage'
import ConfirmDelete from './components/ConfirmDelete'
import ReportView from './components/ReportView'
import ResearchPage from './components/ResearchPage'
import Sidebar from './components/Sidebar'
import ThemeSwitch from './components/ThemeSwitch'
import TopicView from './components/TopicView'
import { closeAfterDelete, deletedMessage, readSidebarCollapsed, saveSidebarCollapsed } from './library'
import { useResearchJob } from './useResearchJob'
import { useTheme } from './useTheme'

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

export default function App() {
  const [status, setStatus] = useState<Status>({ state: 'checking' })
  const [theme, toggleTheme] = useTheme()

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

  // After the first connection, a quiet check every 15 s: if the server stops, the page keeps
  // everything it shows (chat, progress) and only warns, instead of switching to "Not connected".
  const [serverUp, setServerUp] = useState(true)
  const connected = status.state === 'connected'
  useEffect(() => {
    if (!connected) return
    const timer = setInterval(() => {
      getHealth().then(
        () => setServerUp((wasUp) => {
          if (!wasUp) void loadStatus().then(setStatus) // back again: refresh the saved research
          return true
        }),
        () => setServerUp(false),
      )
    }, HEARTBEAT_SECONDS * 1000)
    return () => clearInterval(timer)
  }, [connected])

  // What is open on top of the tabs: a saved research (from the sidebar) and/or a report.
  // A report shows over its topic, so Back from the report returns to the topic. (Plain state, no router: D-070.)
  const [openTopic, setOpenTopic] = useState<string | null>(null)
  const [openReport, setOpenReport] = useState<string | null>(null)
  const showingTab = !openTopic && !openReport

  // Which page is shown. Both stay mounted (only hidden), so a running job and a chat keep their state.
  const [tab, setTab] = useState<'research' | 'ask'>('research')

  // The research job lives here, so both the research page and the chat's offer can start it.
  // When a job ends, the saved-research list is reloaded (new research appears at once).
  const research = useResearchJob(() => void loadStatus().then(setStatus))

  /** The chat's "Research it" button: the click is the user's yes (D-061). */
  function researchOffer(offer: ResearchOffer) {
    showTab('research')
    void research.start(offer.topic, offer.questions, offer.pages)
  }

  function showTab(name: 'research' | 'ask') {
    setTab(name)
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

  /** "+ New research": back to the empty research start. A running research keeps going
   *  (its progress stays on the Research page); a finished one is cleared. */
  function newResearch() {
    showTab('research')
    setNotice(null)
    const running = research.job && !['done', 'failed'].includes(research.job.status)
    if (!running) research.reset()
  }

  function retry() {
    setStatus({ state: 'checking' })
    setAttempt((n) => n + 1)
  }

  const sidebarMessage =
    status.state === 'checking' ? "Connecting to the agent's server…" : status.state === 'offline' ? 'Not connected.' : undefined

  return (
    <div className="min-h-screen bg-slate-50 text-slate-800 dark:bg-slate-950 dark:text-slate-200 md:flex">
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
        footer={
          <>
            <ThemeSwitch theme={theme} onToggle={toggleTheme} />
            <StatusBadge state={status.state === 'connected' && !serverUp ? 'offline' : status.state} compact={collapsed} />
          </>
        }
      />

      <div className="min-w-0 flex-1">
        {/* The Research/Ask tabs stay until the input box's own switch replaces them (9e, task 2). */}
        <nav className="mx-auto flex max-w-5xl gap-1 px-6 pt-6 text-sm" aria-label="Pages">
          {(['research', 'ask'] as const).map((name) => (
            <button
              key={name}
              onClick={() => showTab(name)}
              className={`rounded-md px-3 py-1.5 ${tab === name && showingTab ? 'bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900' : 'hover:bg-slate-100 dark:hover:bg-slate-800'}`}
            >
              {name === 'research' ? 'Research' : 'Ask'}
            </button>
          ))}
        </nav>

        <main className="mx-auto max-w-5xl px-6 py-6">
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

          {status.state === 'connected' && status.topics.length === 0 && (
            <p className="mb-4 rounded-md border border-blue-200 dark:border-blue-900 bg-blue-50 dark:bg-blue-950/40 px-3 py-2 text-sm text-blue-900 dark:text-blue-200">
              Nothing has been researched yet. Enter a topic on the Research tab: questions on the Ask tab are answered
              from what research saved.
            </p>
          )}

          {status.state === 'connected' && (
            <div className="min-w-0">
              {openReport && (
                <ReportView name={openReport} onBack={() => setOpenReport(null)} backLabel={openTopic ? 'Back to the research' : 'Back'} />
              )}
              {openTopic && !openReport && (
                // A new key after a rename makes the details load again, with the new name.
                <TopicView key={`${openTopic}|${status.topics.find((t) => t.name === openTopic)?.title}`} name={openTopic} onOpenReport={setOpenReport} />
              )}

              {/* The tabs stay mounted (only hidden), so a chat and a running job keep their state. */}
              <div className={showingTab && tab === 'ask' ? '' : 'hidden'}>
                <ChatPage onResearch={researchOffer} hasResearch={status.topics.length > 0} />
              </div>
              <div className={showingTab && tab === 'research' ? '' : 'hidden'}>
                <ResearchPage research={research} onOpenReport={setOpenReport} limits={status.limits} />
              </div>
            </div>
          )}
        </main>
      </div>
    </div>
  )
}

const HEARTBEAT_SECONDS = 15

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
