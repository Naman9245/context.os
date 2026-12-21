import { useEffect, useState } from 'react'
import { Card, Readout } from '../ui'
import { api, type Sorter } from '../../lib/api'
import { count } from '../../lib/labels'

const AI_NAMES: Record<string, string> = { gemini: 'Gemini', groq: 'Groq' }

/** What Kubo has learned to sort by, and the switch for asking the AI about the rest.
 *  `scanned` changes when a scan ends, so the numbers follow. */
export default function Learned({ scanned }: { scanned: string | null }) {
  const [sorter, setSorter] = useState<Sorter | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api.get<Sorter>('/organize/sorter').then(setSorter, (e) => setError(String(e)))
  }, [scanned])

  if (error) return <p className="text-sm text-red-600">{error}</p>
  if (!sorter?.learned) return null
  const { subjects, courses, files, tried, right } = sorter.learned
  const ai = sorter.ai && (AI_NAMES[sorter.ai] ?? sorter.ai)

  const askAi = async (on: boolean) => {
    setError(null)
    try {
      setSorter(await api.put<Sorter>('/organize/sorter', { ask_ai: on }))
    } catch (e) {
      setError(String(e))
    }
  }

  return (
    <Card tone="screen">
      <Readout className="text-glow">What Kubo has learned</Readout>
      <p className="mt-2 font-display text-lg leading-snug font-bold">
        {count(subjects, 'subject')}
        {courses > 0 && `, ${count(courses, 'course')} from your syllabus`}, and the words of{' '}
        {count(files, 'file')}.
      </p>
      <p className="mt-1 text-sm text-stone-300">
        {tried > 0 && `Tested on those files by their words alone, Kubo named ${right} of ${tried} right. `}
        All of it stays on this laptop, and every file you correct teaches it more.
      </p>
      {ai && (
        <label className="mt-3 flex items-start gap-2 text-sm">
          <input
            type="checkbox"
            className="mt-1"
            checked={sorter.ask_ai}
            onChange={(e) => void askAi(e.target.checked)}
          />
          <span>
            Ask {ai} about a file Kubo can't place itself
            <span className="block text-stone-300">
              Its first lines go to {ai}, never those of a paper that looks private.
            </span>
          </span>
        </label>
      )}
    </Card>
  )
}
