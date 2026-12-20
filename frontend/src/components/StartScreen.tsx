import { APP_NAME, TAGLINE } from '../brand'
import type { ComponentProps } from 'react'
import Composer from './Composer'
import { MODES } from '../composer'

type Props = ComponentProps<typeof Composer> & {
  hasResearch: boolean // false: nothing saved yet, so Ask could only say "I don't know"
}

/** The empty start (9e, D-091): a big friendly heading and the input box, in the centre of the page. */
export default function StartScreen({ hasResearch, ...composer }: Props) {
  return (
    <div className="mx-auto flex min-h-[70vh] max-w-3xl flex-col justify-center gap-6 py-8">
      <p className="-mb-3 text-center text-sm text-slate-600 dark:text-slate-400">
        <span className="font-semibold text-slate-800 dark:text-slate-200">{APP_NAME}</span> – {TAGLINE}
      </p>
      <h2 className="text-center text-3xl font-semibold tracking-tight text-slate-900 dark:text-slate-100 md:text-4xl">
        {MODES[composer.mode].heading}
      </h2>
      <Composer {...composer} />
      {!hasResearch && (
        <p className="text-center text-sm text-slate-500 dark:text-slate-400">
          Nothing has been researched yet. Start with a topic: questions in Ask mode are answered from what research saved.
        </p>
      )}
    </div>
  )
}
