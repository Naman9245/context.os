import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import Page from '../components/Page'
import ErrorBoundary from '../components/ErrorBoundary'
import EventLog from '../components/EventLog'
import ExtensionSettings from '../components/ExtensionSettings'
import FolderPicker from '../components/organize/FolderPicker'
import TalkSettings from '../components/TalkSettings'
import VoiceSettings from '../components/VoiceSettings'
import { ArrowCircle, Badge, Button, Card, Notice, SubjectDot, inputClass } from '../components/ui'
import { api, type Folders, type Health, type Subject } from '../lib/api'
import { loadName, saveName } from '../lib/prefs'

const EMPTY = { name: '', code: '', aliases: '', semester: '' }

export default function Settings() {
  // A draft, so spaces can be typed between names; the saved name is trimmed.
  const [nameDraft, setNameDraft] = useState(loadName)
  const [subjects, setSubjects] = useState<Subject[]>([])
  const [health, setHealth] = useState<Health | null>(null)
  const [folders, setFolders] = useState<Folders | null>(null)
  const [form, setForm] = useState(EMPTY)
  const [editingId, setEditingId] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [testResult, setTestResult] = useState<string | null>(null)

  const load = () => api.get<Subject[]>('/subjects').then(setSubjects)

  useEffect(() => {
    load()
    api.get<Health>('/health').then(setHealth)
    api.get<Folders>('/folders').then(setFolders)
  }, [])

  const body = () => ({
    name: form.name,
    code: form.code || null,
    aliases: form.aliases.split(','),
    semester: form.semester || null,
  })

  const save = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    try {
      if (editingId) await api.put(`/subjects/${editingId}`, body())
      else await api.post('/subjects', body())
      setForm(EMPTY)
      setEditingId(null)
      await load()
    } catch (err) {
      setError(String(err))
    }
  }

  const edit = (s: Subject) => {
    setEditingId(s.id)
    setForm({
      name: s.name,
      code: s.code ?? '',
      aliases: s.aliases.join(', '),
      semester: s.semester ?? '',
    })
  }

  const remove = async (s: Subject) => {
    const files = s.documents ? ` Its ${s.documents} file(s) stay where they are.` : ''
    if (!window.confirm(`Remove the subject "${s.name}"?${files}`)) return
    await api.del(`/subjects/${s.id}`)
    await load()
  }

  return (
    <Page title="Settings" subtitle="You, your subjects, and how ContextOS is set up.">
      <div className="space-y-6">
        <section id="you" className="scroll-mt-20">
          <h2 className="font-semibold">You</h2>
          <p className="mb-3 text-sm text-stone-500">
            What Kubo calls you on Home. Kept in this browser only.
          </p>
          <Card>
            <label className="flex max-w-sm flex-col gap-1.5 text-sm">
              <span className="font-medium">Your name</span>
              <input
                className={inputClass}
                value={nameDraft}
                maxLength={40}
                placeholder="e.g. Naman"
                autoComplete="given-name"
                onChange={(e) => {
                  setNameDraft(e.target.value)
                  saveName(e.target.value)
                }}
              />
            </label>
          </Card>
        </section>

        <section>
          <h2 className="font-semibold">Subjects</h2>
          <p className="mb-3 text-sm text-stone-500">
            Add the courses you are taking this semester. Include the short names and course
            codes that appear in your file names (like <em>DBMS</em> or <em>BCS403</em>) so files
            get sorted without needing the AI.
          </p>

          <Card>
            <form onSubmit={save} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-[2fr_1fr_2fr_1fr_auto]">
              <label className="text-xs text-stone-500">
                Name
                <input
                  className={inputClass}
                  required
                  value={form.name}
                  placeholder="Database Management Systems"
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                />
              </label>
              <label className="text-xs text-stone-500">
                Course code
                <input
                  className={inputClass}
                  value={form.code}
                  placeholder="BCS403"
                  onChange={(e) => setForm({ ...form, code: e.target.value })}
                />
              </label>
              <label className="text-xs text-stone-500">
                Other names (comma-separated)
                <input
                  className={inputClass}
                  value={form.aliases}
                  placeholder="DBMS, Databases"
                  onChange={(e) => setForm({ ...form, aliases: e.target.value })}
                />
              </label>
              <label className="text-xs text-stone-500">
                Semester
                <input
                  className={inputClass}
                  value={form.semester}
                  placeholder="Sem 4"
                  onChange={(e) => setForm({ ...form, semester: e.target.value })}
                />
              </label>
              <div className="flex items-end gap-2">
                <Button variant="primary" type="submit">
                  {editingId ? 'Save' : 'Add'}
                </Button>
                {editingId && (
                  <Button
                    type="button"
                    variant="ghost"
                    onClick={() => {
                      setEditingId(null)
                      setForm(EMPTY)
                    }}
                  >
                    Cancel
                  </Button>
                )}
              </div>
            </form>
            {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
          </Card>

          {subjects.length > 0 && (
            <Card pad={false} className="mt-3">
              <ul className="divide-y divide-stone-200 dark:divide-stone-800">
                {subjects.map((s) => (
                  <li key={s.id} className="flex flex-wrap items-center gap-2 px-4 py-2 text-sm">
                    <SubjectDot color={s.color} />
                    <span className="font-medium">{s.name}</span>
                    {s.code && <Badge>{s.code}</Badge>}
                    {s.aliases.map((a) => (
                      <Badge key={a}>{a}</Badge>
                    ))}
                    {s.semester && <span className="text-stone-500">{s.semester}</span>}
                    <span className="text-stone-400">
                      · {s.documents} file{s.documents === 1 ? '' : 's'}
                    </span>
                    <span className="ml-auto flex gap-1">
                      <Button variant="ghost" onClick={() => edit(s)}>
                        Edit
                      </Button>
                      <Button variant="danger" onClick={() => remove(s)}>
                        Remove
                      </Button>
                    </span>
                  </li>
                ))}
              </ul>
            </Card>
          )}
        </section>

        <section id="folders" className="scroll-mt-20">
          <h2 className="mb-3 font-semibold">Folders</h2>
          {folders && (
            <ErrorBoundary area="part" label="Settings: folders">
              <FolderPicker folders={folders} onSaved={setFolders} />
            </ErrorBoundary>
          )}
          {health && (
            <p className="mt-2 text-sm text-stone-500">
              {health.watching
                ? 'New files in them are noticed by themselves. '
                : 'Kubo is not watching them: press Scan now on the Organize page for new files. '}
              What you approve goes to your library,{' '}
              <span className="font-mono text-xs break-all">{health.library_root}</span>.
            </p>
          )}
        </section>

        <VoiceSettings />

        <TalkSettings />

        {health && <ExtensionSettings initial={health} />}

        {health && (
          <section>
            <h2 className="mb-3 font-semibold">Setup</h2>
            <Card>
              <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-[auto_1fr]">
                <dt className="text-stone-500">AI</dt>
                <dd>
                  {health.llm_provider === 'none'
                    ? 'Off - files are sorted by rules only, nothing leaves this computer'
                    : `${health.llm_provider} · ${health.llm_model}`}
                  {health.llm_problem && (
                    <span className="block break-words text-amber-700 dark:text-amber-300">{health.llm_problem}</span>
                  )}
                </dd>
                <dt className="text-stone-500">Scanned PDFs (OCR)</dt>
                <dd>
                  {health.ocr_available ? (
                    'Available'
                  ) : (
                    <>
                      Not installed - run{' '}
                      <code className="font-mono break-all">{health.ocr_install}</code>
                    </>
                  )}
                </dd>
                <dt className="text-stone-500">Reminders</dt>
                <dd>
                  {health.reminder_days.length
                    ? `${health.reminder_days.join(' and ')} days before each deadline`
                    : 'Off'}
                  {!health.notifications_available && ' (desktop notifications unavailable)'}
                  <div className="mt-1 flex items-center gap-2">
                    <Button
                      onClick={async () => {
                        const r = await api.post<{ sent: boolean }>('/tasks/test-notification')
                        setTestResult(
                          r.sent ? 'Sent - check the top of your screen.' : "Couldn't show it.",
                        )
                      }}
                    >
                      Send a test reminder
                    </Button>
                    {testResult && <span className="text-xs text-stone-500">{testResult}</span>}
                  </div>
                </dd>
                <dt className="text-stone-500">Library</dt>
                <dd className="font-mono text-xs break-all">{health.library_root}</dd>
              </dl>
            </Card>
            <div className="mt-3">
              <Notice tone="info">
                These are set in <code className="font-mono">backend/.env</code>. Restart Kubo (or{' '}
                <code className="font-mono">contextos serve</code>) after changing them.
              </Notice>
            </div>
          </section>
        )}

        <EventLog />

        <section>
          <h2 className="mb-3 font-semibold">Diagnostics</h2>
          <Link
            to="/settings/diagnostics"
            className="group flex items-center gap-4 rounded-2xl border border-stone-300/70 bg-stone-50 p-5 transition hover:border-stone-400 dark:border-stone-800 dark:bg-stone-900 dark:hover:border-stone-600"
          >
            <span className="min-w-0 flex-1">
              <span className="block font-medium">Is everything healthy?</span>
              <span className="mt-1 block text-sm text-stone-500">
                Version, the AI's status, the slowest requests and the latest errors, with a report
                to copy into a bug report.
              </span>
            </span>
            <ArrowCircle />
          </Link>
        </section>
      </div>
    </Page>
  )
}
