import { useWindowVirtualizer } from '@tanstack/react-virtual'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import Page from '../components/Page'
import { Badge, Card, Notice, SubjectDot, inputClass } from '../components/ui'
import { api, wasAborted, type Doc, type DocType, type FileGroup, type FilePage } from '../lib/api'
import { buildRows, subjectChoices, type FileRow } from '../lib/fileRows'
import { DOC_TYPES, typeLabel } from '../lib/labels'

// Files come a page at a time and only the rows on screen are drawn, so a
// library of ten thousand files opens fast and scrolls smoothly. Search and the
// filters run on the server.
const PAGE_SIZE = 60 // about three screens; the next page loads well before the end
const ESTIMATE: Record<FileRow['kind'], number> = { semester: 48, subject: 56, file: 41 }

// `filters` is the search the list was loaded for (it lags while you type).
type List = { docs: Doc[]; total: number; groups: FileGroup[]; filters: string }

export default function Files() {
  const [list, setList] = useState<List | null>(null)
  const [query, setQuery] = useState('')
  // The subject filter lives in the address (?subject=DBMS), so the sidebar can link to it.
  const [params, setParams] = useSearchParams()
  const subject = params.get('subject') ?? ''
  const setSubject = (s: string) => setParams(s ? { subject: s } : {}, { replace: true })
  const [docType, setDocType] = useState<DocType | ''>('')
  const [library, setLibrary] = useState<FileGroup[]>([])
  const [error, setError] = useState<string | null>(null)
  const [loadingMore, setLoadingMore] = useState(false)
  // Bumped for every new search, so a page that arrives late is not added to it.
  const generation = useRef(0)
  const sentinel = useRef<HTMLDivElement>(null)
  // Where the list starts on the page; it moves when the lines above it change.
  const [scrollMargin, setScrollMargin] = useState(0)
  const trackList = useCallback((el: HTMLDivElement | null) => {
    if (!el?.parentElement) return
    const update = () => setScrollMargin(el.offsetTop)
    update()
    const watch = new ResizeObserver(update)
    watch.observe(el.parentElement)
    return () => watch.disconnect()
  }, [])

  const filters = useMemo(() => {
    const p = new URLSearchParams()
    if (query.trim()) p.set('q', query.trim())
    if (subject) p.set('subject', subject)
    if (docType) p.set('doc_type', docType)
    return p.toString()
  }, [query, subject, docType])

  // Every subject in the library, for the filter (counts only, no files).
  useEffect(() => {
    api.get<FilePage>('/files?limit=0').then((p) => setLibrary(p.groups), () => setLibrary([]))
  }, [])

  // The first page for the current search, asked at every keystroke: the server is
  // on this laptop, and the request for the key before is cancelled.
  useEffect(() => {
    const controller = new AbortController()
    const gen = ++generation.current
    api.get<FilePage>(`/files?limit=${PAGE_SIZE}&${filters}`, { signal: controller.signal }).then(
      (p) => {
        if (gen !== generation.current) return
        setError(null)
        setList({ docs: p.items, total: p.total, groups: p.groups, filters })
      },
      (e) => {
        if (!wasAborted(e)) setError(String(e))
      },
    )
    return () => controller.abort()
  }, [filters])

  const complete = list !== null && list.docs.length >= list.total
  const rows = useMemo(() => (list ? buildRows(list.docs, list.groups, complete) : []), [list, complete])

  // Nearing the end of what is loaded: fetch the next page.
  useEffect(() => {
    const end = sentinel.current
    if (!end || !list || complete) return
    const more = new IntersectionObserver(
      (entries) => {
        if (!entries.some((e) => e.isIntersecting) || loadingMore) return
        const gen = generation.current
        setLoadingMore(true)
        api
          .get<FilePage>(`/files?limit=${PAGE_SIZE}&offset=${list.docs.length}&${filters}`)
          .then(
            (p) => {
              if (gen !== generation.current) return
              setList((l) => l && { ...l, docs: [...l.docs, ...p.items], total: p.total })
            },
            (e) => setError(String(e)),
          )
          .finally(() => setLoadingMore(false))
      },
      { rootMargin: '1200px 0px' },
    )
    more.observe(end)
    return () => more.disconnect()
  }, [list, complete, filters, loadingMore])

  const virtualizer = useWindowVirtualizer({
    count: rows.length,
    estimateSize: (i) => ESTIMATE[rows[i].kind],
    getItemKey: (i) => rows[i].key,
    overscan: 12,
    scrollMargin,
  })

  const open = async (doc: Doc) => {
    setError(null)
    try {
      await api.post(`/files/${doc.id}/open`)
    } catch (e) {
      setError(String(e))
    }
  }

  const filtered = Boolean(query.trim() || subject || docType)
  // Typed ahead of the results: say so rather than show the last search's count.
  const searching = list !== null && list.filters !== filters

  return (
    <Page title="Files" subtitle="Your organised library.">
      <div className="space-y-4">
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-[1fr_auto_auto]">
          <input
            className={inputClass}
            type="search"
            placeholder="Search titles, file names, subjects…"
            aria-label="Search your files"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <select
            className={inputClass}
            aria-label="Subject"
            value={subject}
            onChange={(e) => setSubject(e.target.value)}
          >
            <option value="">All subjects</option>
            {subjectChoices(library, subject).map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
          <select
            className={inputClass}
            aria-label="Type"
            value={docType}
            onChange={(e) => setDocType(e.target.value as DocType | '')}
          >
            <option value="">All types</option>
            {DOC_TYPES.map((t) => (
              <option key={t.value} value={t.value}>
                {t.label}
              </option>
            ))}
          </select>
        </div>

        {error && <Notice tone="bad">{error}</Notice>}

        {list !== null && (list.total > 0 || searching) && (
          <p
            className="text-sm text-stone-500"
            aria-live="polite"
            data-testid="file-count"
            data-showing={list.filters}
          >
            {searching
              ? 'Searching...'
              : `${list.total.toLocaleString()} ${list.total === 1 ? 'file' : 'files'}${filtered ? ' match' : ''}`}
          </p>
        )}

        {list !== null && list.total === 0 && !filtered && !searching && (
          <Card className="py-10 text-center">
            <p className="font-medium">Your library is empty.</p>
            <p className="mt-1 text-sm text-stone-500">
              Approve some moves on the{' '}
              <Link to="/organize" className="text-accent hover:underline">
                Organize
              </Link>{' '}
              page and they will appear here.
            </p>
          </Card>
        )}
        {list !== null && list.total === 0 && filtered && !searching && (
          <p className="py-6 text-center text-sm text-stone-500">No files match.</p>
        )}

        <div ref={trackList} className="relative w-full" style={{ height: virtualizer.getTotalSize() }}>
          {virtualizer.getVirtualItems().map((item) => (
            <div
              key={item.key}
              data-index={item.index}
              ref={virtualizer.measureElement}
              className="absolute top-0 left-0 w-full"
              style={{ transform: `translateY(${item.start - scrollMargin}px)` }}
            >
              <Row row={rows[item.index]} onOpen={open} />
            </div>
          ))}
        </div>
        <div ref={sentinel} aria-hidden />
        {loadingMore && <p className="text-center text-sm text-stone-500">Loading more files...</p>}
      </div>
    </Page>
  )
}

function Row({ row, onOpen }: { row: FileRow; onOpen: (doc: Doc) => void }) {
  if (row.kind === 'semester') {
    return (
      <h2 className={`${row.first ? '' : 'pt-5'} pb-3 font-display text-xl font-extrabold tracking-tight`}>
        {row.semester}
      </h2>
    )
  }
  if (row.kind === 'subject') {
    // The top of the subject's card, tinted in its colour like a binder divider.
    return (
      <div className="rounded-t-2xl border border-b-0 border-stone-300/70 bg-stone-50 dark:border-stone-800 dark:bg-stone-900">
        <div
          // The card's 18px corner (rounded-2xl) less its 1px border.
          className="flex items-center gap-2.5 rounded-t-[17px] px-5 pt-4 pb-3"
          style={{ background: `${row.color ?? '#a1a1aa'}26` }}
        >
          <SubjectDot color={row.color} />
          <span className="min-w-0 truncate font-display text-lg font-bold">{row.subject}</span>
          <span className="shrink-0 text-sm text-stone-500">
            {row.count.toLocaleString()} {row.count === 1 ? 'file' : 'files'}
          </span>
        </div>
      </div>
    )
  }
  const d = row.doc
  return (
    <div className={row.last ? 'pb-3' : ''}>
      <div
        className={`border-x border-stone-300/70 bg-stone-50 dark:border-stone-800 dark:bg-stone-900 ${
          row.last ? 'rounded-b-2xl border-b' : ''
        }`}
      >
        <button
          onClick={() => onOpen(d)}
          className={`flex w-full items-center gap-3 px-5 py-2.5 text-left text-sm hover:bg-stone-100 dark:hover:bg-stone-800/50 ${
            row.first ? '' : 'border-t border-stone-100 dark:border-stone-800'
          } ${row.last ? 'rounded-b-[17px]' : ''}`}
          title={d.current_path}
        >
          <Badge>{typeLabel(d.doc_type)}</Badge>
          <span className="min-w-0 flex-1 truncate">{d.title ?? d.filename}</span>
          <span className="hidden max-w-[40%] truncate font-mono text-xs text-stone-400 sm:block">
            {d.filename}
          </span>
        </button>
      </div>
    </div>
  )
}
