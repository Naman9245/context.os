import { useEffect, useState } from 'react'
import { FolderIcon } from '../icons'
import { Badge, Button, Card, Notice, inputClass } from '../ui'
import { api, type Folder, type Folders } from '../../lib/api'
import { count } from '../../lib/labels'

/**
 * The folders Kubo looks in. It suggests the ones that look like studies, and any other can
 * be picked by hand. New folders are scanned as soon as they are added: that makes a plan
 * and moves nothing.
 */
export default function FolderPicker({
  folders,
  onSaved,
  onDone,
}: {
  folders: Folders
  onSaved: (folders: Folders) => void
  /** Adds a "Done" button (Organize). In Settings the list is always there. */
  onDone?: () => void
}) {
  const [found, setFound] = useState<Folder[] | null>(null)
  const [ticked, setTicked] = useState<Set<string>>(new Set())
  const [browsing, setBrowsing] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const paths = folders.folders.map((f) => f.path)

  // What is in the list isn't suggested, so the suggestions follow it.
  useEffect(() => {
    let alive = true
    api.get<Folder[]>('/folders/suggestions').then(
      (f) => alive && setFound(f),
      (e) => alive && setError(String(e)),
    )
    return () => {
      alive = false
    }
  }, [folders])

  const save = async (list: string[]) => {
    setSaving(true)
    setError(null)
    try {
      onSaved(await api.put<Folders>('/folders', { folders: list }))
      setTicked(new Set())
      return true
    } catch (e) {
      setError(String(e))
      return false
    } finally {
      setSaving(false)
    }
  }

  const toggle = (path: string) =>
    setTicked((prev) => {
      const next = new Set(prev)
      if (!next.delete(path)) next.add(path)
      return next
    })

  // "Done" without adding anything is an answer too: Kubo needn't ask again.
  const done = async () => {
    if (folders.chosen || (await save(paths))) onDone?.()
  }

  return (
    <Card>
      <h2 className="font-display text-lg font-bold">Where Kubo looks for files</h2>
      <p className="mt-1 text-sm text-stone-500">
        In these folders and the folders inside them. Your files are read on this laptop, and nothing
        moves until you say so.
      </p>

      <ul className="mt-3 divide-y divide-stone-200 dark:divide-stone-800" aria-label="Folders Kubo looks in">
        {folders.folders.map((f) => (
          <li key={f.path} className="flex items-center gap-3 py-2">
            <FolderLabel folder={f} />
            {f.missing ? (
              <Badge tone="warn" title="It was moved or renamed, or it is on a stick that isn't in">
                not there now
              </Badge>
            ) : (
              <FileCount folder={f} most={folders.count_to} />
            )}
            <Button
              variant="ghost"
              disabled={saving}
              onClick={() => void save(paths.filter((p) => p !== f.path))}
              aria-label={`Stop looking in ${f.name}`}
            >
              Remove
            </Button>
          </li>
        ))}
        {paths.length === 0 && (
          <li className="py-2 text-sm text-stone-500">None yet. Add your college folders below.</li>
        )}
      </ul>

      {found === null && !error && (
        <p className="mt-3 text-sm text-stone-500">Looking for your study folders…</p>
      )}
      {found !== null && found.length > 0 && (
        // min-w-0: a fieldset is otherwise as wide as the longest path in it.
        <fieldset className="mt-4 min-w-0 rounded-xl bg-stone-100 p-4 dark:bg-stone-950">
          <legend className="sr-only">Study folders Kubo found</legend>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm font-semibold">These look like your studies</p>
            <Button
              variant="ghost"
              onClick={() =>
                setTicked(ticked.size === found.length ? new Set() : new Set(found.map((f) => f.path)))
              }
            >
              {ticked.size === found.length ? 'Tick none' : 'Tick all'}
            </Button>
          </div>
          <ul className="max-h-80 overflow-y-auto">
            {found.map((f) => (
              <li key={f.path}>
                <label className="flex items-center gap-3 py-1.5">
                  <input type="checkbox" checked={ticked.has(f.path)} onChange={() => toggle(f.path)} />
                  <FolderLabel folder={f} />
                  <FileCount folder={f} most={folders.count_to} />
                </label>
              </li>
            ))}
          </ul>
          <Button
            variant="primary"
            className="mt-2"
            disabled={ticked.size === 0 || saving}
            onClick={() => void save([...paths, ...ticked])}
          >
            {saving ? 'Adding…' : ticked.size === 0 ? 'Add folders' : `Add ${count(ticked.size, 'folder')}`}
          </Button>
        </fieldset>
      )}

      {browsing && <Browse watched={paths} saving={saving} onAdd={(path) => save([...paths, path])} />}
      {error && (
        <div className="mt-3">
          <Notice tone="bad">{error}</Notice>
        </div>
      )}

      <div className="mt-4 flex flex-wrap items-center gap-2">
        <Button onClick={() => setBrowsing(!browsing)} aria-expanded={browsing}>
          {browsing ? 'Close the list' : 'Pick another folder'}
        </Button>
        {onDone && (
          <Button variant="ghost" onClick={() => void done()} disabled={saving}>
            Done
          </Button>
        )}
      </div>
    </Card>
  )
}

function FolderLabel({ folder }: { folder: Folder }) {
  return (
    <>
      <FolderIcon className="shrink-0 text-stone-400" />
      <span className="min-w-0 flex-1">
        <span className="block truncate text-sm font-medium">{folder.name}</span>
        <span className="block truncate font-mono text-xs text-stone-500" title={folder.path}>
          {folder.path}
        </span>
      </span>
    </>
  )
}

function FileCount({ folder, most }: { folder: Folder; most: number }) {
  return (
    <span className="shrink-0 text-xs text-stone-500">
      {folder.files >= most ? `${most}+ files` : count(folder.files, 'file')}
    </span>
  )
}

/** Walk through the folders of this laptop to one Kubo didn't suggest, or paste its path. */
function Browse({
  watched,
  saving,
  onAdd,
}: {
  watched: string[]
  saving: boolean
  onAdd: (path: string) => Promise<boolean>
}) {
  const [trail, setTrail] = useState<Folder[]>([]) // how we got here; empty is the start
  const [inside, setInside] = useState<Folder[] | null>(null)
  const [typed, setTyped] = useState('')
  const [error, setError] = useState<string | null>(null)
  const here = trail.at(-1)?.path

  useEffect(() => {
    let alive = true
    api.get<Folder[]>(`/folders/inside${here ? `?path=${encodeURIComponent(here)}` : ''}`).then(
      (f) => {
        if (!alive) return
        setInside(f)
        setError(null)
      },
      (e) => alive && setError(String(e)),
    )
    return () => {
      alive = false
    }
  }, [here])

  return (
    <div className="mt-4 rounded-xl bg-stone-100 p-4 dark:bg-stone-950">
      <div className="flex items-center gap-2">
        {trail.length > 0 && (
          <Button variant="ghost" onClick={() => setTrail(trail.slice(0, -1))}>
            Back
          </Button>
        )}
        <p className="min-w-0 truncate text-sm font-semibold">
          {trail.length > 0 ? trail.map((f) => f.name).join(' / ') : 'Start in'}
        </p>
      </div>
      <ul className="mt-1 max-h-72 overflow-y-auto" aria-label="Folders on this laptop">
        {inside?.map((f) => (
          <li key={f.path} className="flex items-center gap-2 py-0.5">
            <button
              onClick={() => setTrail([...trail, f])}
              className="flex min-w-0 flex-1 items-center gap-3 rounded-lg px-2 py-1.5 text-left text-sm hover:bg-stone-200 dark:hover:bg-stone-800"
            >
              <FolderIcon className="shrink-0 text-stone-400" />
              <span className="truncate">{f.name}</span>
            </button>
            {f.watched || watched.includes(f.path) ? (
              <Badge tone="good">in the list</Badge>
            ) : (
              <Button
                variant="ghost"
                disabled={saving}
                onClick={() => void onAdd(f.path)}
                aria-label={`Add ${f.name}`}
              >
                Add
              </Button>
            )}
          </li>
        ))}
        {inside?.length === 0 && <li className="px-2 py-1.5 text-sm text-stone-500">No folders in here.</li>}
      </ul>
      {error && <p className="mt-1 text-sm text-red-600">{error}</p>}
      <form
        className="mt-3 flex gap-2"
        onSubmit={async (e) => {
          e.preventDefault()
          if (typed.trim() && (await onAdd(typed.trim()))) setTyped('')
        }}
      >
        <input
          className={inputClass}
          aria-label="A folder's path"
          placeholder="Or paste a folder's path"
          value={typed}
          onChange={(e) => setTyped(e.target.value)}
        />
        <Button type="submit" disabled={!typed.trim() || saving}>
          Add
        </Button>
      </form>
    </div>
  )
}
