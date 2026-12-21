import { useState } from 'react'
import { Button, Card } from '../ui'
import type { Doc } from '../../lib/api'
import { count } from '../../lib/labels'

/** The files that stay where they are: the ones Kubo took for something else than college
 *  work, with its reason, and the ones the student left. */
export default function LeftFiles({ docs, onBack }: { docs: Doc[]; onBack: (doc: Doc) => void }) {
  const [open, setOpen] = useState(false)
  if (docs.length === 0) return null
  const byKubo = docs.filter((d) => d.left_by === 'kubo').length

  return (
    <section aria-label="Files left where they are">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-stone-500">
          {count(docs.length, 'file')} left where {docs.length === 1 ? 'it is' : 'they are'}
        </h2>
        <Button variant="ghost" onClick={() => setOpen(!open)} aria-expanded={open}>
          {open ? 'Hide them' : 'Show them'}
        </Button>
      </div>
      {byKubo > 0 && (
        <p className="text-sm text-stone-500">
          {byKubo < docs.length ? `${byKubo} of them` : docs.length === 1 ? 'It' : 'They'} didn't look like
          college work to Kubo. Bring back any that is.
        </p>
      )}
      {open && (
        <Card pad={false} className="mt-2">
          <ul className="max-h-96 divide-y divide-stone-200 overflow-y-auto text-sm dark:divide-stone-800">
            {docs.map((d) => (
              <li key={d.id} className="flex items-center gap-3 px-4 py-2">
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-mono text-xs" title={d.current_path}>
                    {d.filename}
                  </span>
                  <span className="block text-xs text-stone-500">
                    {d.left_by === 'kubo' ? d.reason : 'you left it'}
                  </span>
                </span>
                <Button variant="ghost" onClick={() => onBack(d)} aria-label={`Bring back ${d.filename}`}>
                  Bring back
                </Button>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </section>
  )
}
