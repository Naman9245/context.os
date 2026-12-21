import type { ReactNode } from 'react'
import { ChevronDownIcon } from '../icons'
import { Badge, Card, SubjectDot } from '../ui'
import { count } from '../../lib/labels'
import { isSure, type PlanFolder as Folder } from '../../lib/plan'

/** One folder of the plan: its files show when it is open, so a long plan stays short. */
export default function PlanFolder({
  folder,
  open,
  onOpen,
  selected,
  onSelect,
  children,
}: {
  folder: Folder
  open: boolean
  onOpen: () => void
  selected: Set<number>
  /** Tick or untick every file of the folder. */
  onSelect: (ids: number[], on: boolean) => void
  children: ReactNode
}) {
  const ids = folder.docs.map((d) => d.id)
  const ticked = ids.filter((id) => selected.has(id)).length
  const unsure = folder.docs.filter((d) => !isSure(d)).length

  return (
    <Card pad={false} className="overflow-hidden">
      <div
        className="flex items-center gap-3 px-4"
        style={{ background: `${folder.color ?? '#a3a9ae'}26` }} // like a binder's divider, as on Files
      >
        <input
          type="checkbox"
          checked={ticked === ids.length}
          ref={(box) => {
            if (box) box.indeterminate = ticked > 0 && ticked < ids.length
          }}
          onChange={() => onSelect(ids, ticked < ids.length)}
          aria-label={`All of ${folder.name}, ${folder.semester}`}
        />
        <button
          onClick={onOpen}
          aria-expanded={open}
          className="flex min-w-0 flex-1 items-center gap-2.5 py-3 text-left"
        >
          <SubjectDot color={folder.color} />
          <span className="min-w-0 truncate font-display text-lg leading-tight font-bold">{folder.name}</span>
          <span className="shrink-0 text-sm text-stone-600 dark:text-stone-300">{count(ids.length, 'file')}</span>
          {unsure > 0 && <Badge tone="warn">{unsure} to check</Badge>}
          <ChevronDownIcon className={`ml-auto shrink-0 transition ${open ? 'rotate-180' : ''}`} />
        </button>
      </div>
      {open && <ul className="divide-y divide-stone-200 dark:divide-stone-800">{children}</ul>}
    </Card>
  )
}
