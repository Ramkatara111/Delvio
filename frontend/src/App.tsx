import { useEffect, useState } from 'react'
import { API_URL, getHealth, getTopics, type ResearchOffer, type TopicSummary } from './api'
import ChatPage from './components/ChatPage'
import ReportView from './components/ReportView'
import ResearchPage from './components/ResearchPage'
import Sidebar from './components/Sidebar'
import TopicView from './components/TopicView'
import { useResearchJob } from './useResearchJob'

/** The connection check: is the agent's server reachable, and what has been researched? */
type Status =
  | { state: 'checking' }
  | { state: 'connected'; topics: TopicSummary[] }
  | { state: 'offline'; message: string }

/** Ask the server whether it is up, and for the saved research. */
async function loadStatus(): Promise<Status> {
  try {
    await getHealth()
    return { state: 'connected', topics: await getTopics() }
  } catch (error) {
    return { state: 'offline', message: error instanceof Error ? error.message : String(error) }
  }
}

export default function App() {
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

  function retry() {
    setStatus({ state: 'checking' })
    setAttempt((n) => n + 1)
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-800">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-6 py-4">
          <h1 className="text-xl font-semibold">AI Research Agent</h1>
          <nav className="flex gap-1 text-sm">
            {(['research', 'ask'] as const).map((name) => (
              <button
                key={name}
                onClick={() => showTab(name)}
                className={`rounded-md px-3 py-1.5 ${tab === name && showingTab ? 'bg-slate-900 text-white' : 'hover:bg-slate-100'}`}
              >
                {name === 'research' ? 'Research' : 'Ask'}
              </button>
            ))}
          </nav>
          <StatusBadge status={status} />
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-8">
        {status.state === 'checking' && <p className="text-slate-500">Connecting to the agent's server…</p>}

        {status.state === 'offline' && (
          <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-red-800">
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

        {status.state === 'connected' && (
          <div className="gap-8 md:grid md:grid-cols-[16rem_1fr]">
            <Sidebar
              topics={status.topics}
              selected={openTopic}
              onSelect={(name) => {
                setOpenTopic(name)
                setOpenReport(null)
              }}
            />

            <div className="mt-6 min-w-0 md:mt-0">
              {openReport && (
                <ReportView name={openReport} onBack={() => setOpenReport(null)} backLabel={openTopic ? 'Back to the research' : 'Back'} />
              )}
              {openTopic && !openReport && <TopicView name={openTopic} onOpenReport={setOpenReport} />}

              {/* The tabs stay mounted (only hidden), so a chat and a running job keep their state. */}
              <div className={showingTab && tab === 'ask' ? '' : 'hidden'}>
                <ChatPage onResearch={researchOffer} />
              </div>
              <div className={showingTab && tab === 'research' ? '' : 'hidden'}>
                <ResearchPage research={research} onOpenReport={setOpenReport} />
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  )
}

function StatusBadge({ status }: { status: Status }) {
  const look = {
    checking: 'bg-slate-100 text-slate-600',
    connected: 'bg-green-100 text-green-800',
    offline: 'bg-red-100 text-red-800',
  }[status.state]
  return (
    <span className={`rounded-full px-3 py-1 text-xs font-medium ${look}`} title={API_URL}>
      {status.state === 'connected' ? 'server connected' : status.state === 'offline' ? 'server offline' : 'checking…'}
    </span>
  )
}
