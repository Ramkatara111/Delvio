import { useEffect, useState } from 'react'
import { API_URL, getHealth, getTopics, type ResearchOffer, type TopicSummary } from './api'
import ChatPage from './components/ChatPage'
import ReportView from './components/ReportView'
import ResearchPage from './components/ResearchPage'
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

  // The report being read, or null for the main page. (Plain state for now: no page addresses yet.)
  const [openReport, setOpenReport] = useState<string | null>(null)

  // Which page is shown. Both stay mounted (only hidden), so a running job and a chat keep their state.
  const [tab, setTab] = useState<'research' | 'ask'>('research')

  // The research job lives here, so both the research page and the chat's offer can start it.
  // When a job ends, the saved-research list is reloaded (new research appears at once).
  const research = useResearchJob(() => void loadStatus().then(setStatus))

  /** The chat's "Research it" button: the click is the user's yes (D-061). */
  function researchOffer(offer: ResearchOffer) {
    setOpenReport(null)
    setTab('research')
    void research.start(offer.topic, offer.questions, offer.pages)
  }

  function retry() {
    setStatus({ state: 'checking' })
    setAttempt((n) => n + 1)
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-800">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-4xl items-center justify-between gap-4 px-6 py-4">
          <h1 className="text-xl font-semibold">AI Research Agent</h1>
          <nav className="flex gap-1 text-sm">
            {(['research', 'ask'] as const).map((name) => (
              <button
                key={name}
                onClick={() => {
                  setTab(name)
                  setOpenReport(null)
                }}
                className={`rounded-md px-3 py-1.5 ${tab === name && !openReport ? 'bg-slate-900 text-white' : 'hover:bg-slate-100'}`}
              >
                {name === 'research' ? 'Research' : 'Ask'}
              </button>
            ))}
          </nav>
          <StatusBadge status={status} />
        </div>
      </header>

      <main className="mx-auto max-w-4xl px-6 py-8">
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

        {status.state === 'connected' && openReport && (
          <ReportView name={openReport} onBack={() => setOpenReport(null)} />
        )}

        {status.state === 'connected' && (
          <div className={openReport || tab !== 'ask' ? 'hidden' : ''}>
            <ChatPage onResearch={researchOffer} />
          </div>
        )}

        <div className={openReport || tab !== 'research' ? 'hidden' : ''}>
          {status.state === 'connected' && <ResearchPage research={research} onOpenReport={setOpenReport} />}

          {status.state === 'connected' && (
            <section className="mt-8">
              <h2 className="text-lg font-medium">Saved research ({status.topics.length})</h2>
              <ul className="mt-3 divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
                {status.topics.map((topic) => (
                  <li key={topic.name} className="flex items-center justify-between gap-4 px-4 py-3">
                    <div>
                      <p className="font-medium">{topic.topic}</p>
                      <p className="text-sm text-slate-500">
                        {topic.when?.replace('T', ' ') ?? 'unknown time'} · {topic.sources} sources ·{' '}
                        {topic.latest_report ? 'report ready' : 'no report yet'}
                      </p>
                    </div>
                    {topic.latest_report && (
                      <button
                        onClick={() => setOpenReport(topic.latest_report)}
                        className="shrink-0 rounded-md border border-slate-300 px-3 py-1.5 text-sm hover:bg-slate-50"
                      >
                        Open report
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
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
