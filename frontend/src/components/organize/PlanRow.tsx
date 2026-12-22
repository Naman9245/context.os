import { useState } from 'react'
import { Badge, Button, inputClass } from '../ui'
import { api, type Doc, type DocType, type EditedDoc, type Subject } from '../../lib/api'
import { DOC_TYPES, formatDue, typeLabel } from '../../lib/labels'
import { isSure } from '../../lib/plan'

/** One file of the plan: what Kubo calls it, why it goes there, and a way to correct it. */
export default function PlanRow({
  doc,
  selected,
  onToggle,
  editing,
  onEdit,
  subjects,
  onSaved,
}: {
  doc: Doc
  selected: boolean
  onToggle: () => void
  editing: boolean
  onEdit: () => void
  subjects: Subject[]
  onSaved: (d: EditedDoc) => void
}) {
  // Its semester and subject are the heading above: only the rest is shown here.
  const [kind, ...file] = (doc.destination ?? '').split('/').slice(-2)

  return (
    <li className={selected ? 'bg-glow-soft/40 dark:bg-stone-800/40' : ''}>
      <div className="flex gap-3 px-4 py-3">
        <input
          type="checkbox"
          className="mt-1.5 self-start"
          checked={selected}
          onChange={onToggle}
          aria-label={`Select ${doc.title ?? doc.filename}`}
        />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span className="min-w-0 font-medium break-words">{doc.title ?? doc.filename}</span>
            <Badge>{typeLabel(doc.doc_type)}</Badge>
            {doc.classified_by === 'you' ? (
              <Badge tone="good">set by you</Badge>
            ) : isSure(doc) ? (
              <Badge tone="good" title={`decided by ${doc.classified_by}`}>
                {doc.classified_by === 'rules' ? 'sure' : 'AI: sure'}
              </Badge>
            ) : (
              <Badge tone="warn" title="Kubo isn't sure - please check">
                check this
              </Badge>
            )}
            {doc.extraction === 'ocr_unavailable' && (
              <Badge tone="warn" title="Scanned PDF - install Tesseract to read it">
                scanned, not read
              </Badge>
            )}
            {doc.error && (
              <Badge tone="bad" title={doc.error}>
                problem
              </Badge>
            )}
            {doc.deadlines.map((d) => (
              <Badge key={d.id} tone="accent" title={d.title}>
                {d.due_at ? `due ${formatDue(d.due_at)}` : 'no due date yet'}
              </Badge>
            ))}
          </div>
          <div className="mt-1 text-xs text-stone-500">
            <button
              className="max-w-full truncate align-bottom font-mono hover:underline"
              title={`Open ${doc.current_path}`}
              onClick={() => api.post(`/files/${doc.id}/open`)}
            >
              {doc.filename}
            </button>
            <span className="px-1.5">→</span>
            <span className="break-words">
              {kind}
              <span className="px-1">/</span>
              <span className="text-stone-800 dark:text-stone-200">{file.join('/')}</span>
            </span>
          </div>
          {doc.reason && <p className="mt-1 text-xs break-words text-stone-500">Why: {doc.reason}</p>}
        </div>
        <Button
          variant="ghost"
          onClick={onEdit}
          className="self-start"
          aria-expanded={editing}
          aria-label={`${editing ? 'Close' : 'Edit'} ${doc.title ?? doc.filename}`}
        >
          {editing ? 'Close' : 'Edit'}
        </Button>
      </div>
      {editing && <EditForm doc={doc} subjects={subjects} onSaved={onSaved} />}
    </li>
  )
}

function EditForm({
  doc,
  subjects,
  onSaved,
}: {
  doc: Doc
  subjects: Subject[]
  onSaved: (d: EditedDoc) => void
}) {
  const [subject, setSubject] = useState(doc.subject ?? '')
  const [docType, setDocType] = useState<DocType>(doc.doc_type)
  const [title, setTitle] = useState(doc.title ?? '')
  // The semester follows the subject until the student types one.
  const [typedSemester, setSemester] = useState<string | null>(null)
  const known = subjects.find((s) => s.name.toLowerCase() === subject.trim().toLowerCase())
  const semester =
    typedSemester ?? (known && known.id !== doc.subject_id ? known.semester : doc.semester) ?? ''
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const save = async (e: React.FormEvent) => {
    e.preventDefault()
    setSaving(true)
    setError(null)
    try {
      onSaved(
        await api.patch<EditedDoc>(`/organize/documents/${doc.id}`, {
          subject,
          doc_type: docType,
          title,
          semester,
        }),
      )
    } catch (e) {
      setError(String(e))
      setSaving(false)
    }
  }

  return (
    <form
      onSubmit={save}
      className="grid grid-cols-1 gap-3 border-t border-stone-200 bg-stone-100 px-4 py-3 sm:grid-cols-2 lg:grid-cols-4 dark:border-stone-800 dark:bg-stone-950"
    >
      <label className="text-xs text-stone-500">
        Subject
        <input
          className={inputClass}
          list={`subjects-${doc.id}`}
          value={subject}
          placeholder="e.g. DBMS"
          onChange={(e) => setSubject(e.target.value)}
        />
        <datalist id={`subjects-${doc.id}`}>
          {subjects.map((s) => (
            <option key={s.id} value={s.name} />
          ))}
        </datalist>
      </label>
      <label className="text-xs text-stone-500">
        Type
        <select
          className={inputClass}
          value={docType}
          onChange={(e) => setDocType(e.target.value as DocType)}
        >
          {DOC_TYPES.map((t) => (
            <option key={t.value} value={t.value}>
              {t.label}
            </option>
          ))}
        </select>
      </label>
      <label className="text-xs text-stone-500">
        Title
        <input className={inputClass} value={title} onChange={(e) => setTitle(e.target.value)} />
      </label>
      <label className="text-xs text-stone-500">
        Semester
        <input
          className={inputClass}
          value={semester}
          placeholder="e.g. Sem 5"
          onChange={(e) => setSemester(e.target.value)}
        />
      </label>
      <div className="flex flex-wrap items-center gap-2 sm:col-span-2 lg:col-span-4">
        <Button variant="primary" type="submit" disabled={saving}>
          {saving ? 'Saving…' : 'Save'}
        </Button>
        <span className="text-xs text-stone-500">
          A new subject name creates that subject. Kubo learns from this: similar files follow.
        </span>
        {error && <span className="text-xs text-red-600">{error}</span>}
      </div>
    </form>
  )
}
