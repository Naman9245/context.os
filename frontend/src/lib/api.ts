// Thin fetch wrapper for the FastAPI backend. All routes live under /api.
//
// Every failure becomes one readable ApiError: the server's own message, the
// error id of an unexpected server error ("Something went wrong (error 7f3a2c).
// Kubo kept a note."), or a plain sentence when the server can't be reached or
// takes too long. Never a stack trace.

export class ApiError extends Error {
  status: number
  /** Set for unexpected server errors: the id the full trace is logged under. */
  errorId: string | null
  constructor(status: number, message: string, errorId: string | null = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.errorId = errorId
  }
  // String(error) is how pages show errors: the message alone, no "Error:" prefix.
  toString() {
    return this.message
  }
}

/** Most requests answer in milliseconds; past this the server is stuck or gone. */
export const DEFAULT_TIMEOUT_MS = 30_000

export const UNREACHABLE = "Can't reach ContextOS. Is it running? Start it with `contextos serve`."
export const TOO_SLOW = 'ContextOS took too long to answer. Try again.'

/** The readable message in an error response body ({detail} or {detail, error_id}). */
export function messageFrom(body: unknown, fallback: string): { message: string; errorId: string | null } {
  if (!body || typeof body !== 'object') return { message: fallback, errorId: null }
  const { detail, error_id } = body as { detail?: unknown; error_id?: unknown }
  const errorId = typeof error_id === 'string' ? error_id : null
  if (typeof detail === 'string' && detail) return { message: detail, errorId }
  // A form that didn't validate: FastAPI lists each problem.
  if (Array.isArray(detail) && detail.length > 0) {
    const parts = detail.map((d) => {
      const item = d as { msg?: unknown; loc?: unknown }
      const field = Array.isArray(item.loc) ? item.loc[item.loc.length - 1] : null
      const msg = typeof item.msg === 'string' ? item.msg : 'is not valid'
      return field && field !== 'body' ? `${field}: ${msg}` : msg
    })
    return { message: parts.join('; '), errorId }
  }
  return { message: fallback, errorId }
}

export type RequestOptions = {
  /** Give up after this long (default 30 s). 0 waits for ever. */
  timeoutMs?: number
  /** Cancel from outside, e.g. a Stop button. */
  signal?: AbortSignal
}

async function request<T>(
  method: string,
  path: string,
  body?: unknown,
  opts: RequestOptions = {},
  answer: 'json' | 'text' = 'json',
): Promise<T> {
  const timeoutMs = opts.timeoutMs ?? DEFAULT_TIMEOUT_MS
  const signals = [opts.signal, timeoutMs > 0 ? AbortSignal.timeout(timeoutMs) : undefined].filter(
    (s): s is AbortSignal => s !== undefined,
  )
  // A Blob (a recording) is sent as it is; anything else as JSON.
  const raw = body instanceof Blob
  let res: Response
  try {
    res = await fetch(`/api${path}`, {
      method,
      headers:
        body === undefined
          ? undefined
          : { 'Content-Type': raw ? body.type || 'application/octet-stream' : 'application/json' },
      body: body === undefined ? undefined : raw ? body : JSON.stringify(body),
      signal: signals.length === 0 ? undefined : signals.length === 1 ? signals[0] : AbortSignal.any(signals),
    })
  } catch (e) {
    if (e instanceof DOMException && e.name === 'TimeoutError') throw new ApiError(0, TOO_SLOW)
    if (e instanceof DOMException && e.name === 'AbortError') throw e // stopped on purpose
    throw new ApiError(0, UNREACHABLE)
  }
  if (!res.ok) {
    let parsed: unknown = null
    try {
      parsed = await res.json()
    } catch {
      // not JSON (a proxy's error page, say): keep the status text
    }
    const { message, errorId } = messageFrom(parsed, res.statusText || `HTTP ${res.status}`)
    throw new ApiError(res.status, message, errorId)
  }
  if (res.status === 204) return undefined as T
  return answer === 'text' ? ((await res.text()) as T) : res.json()
}

export const api = {
  get: <T>(path: string, opts?: RequestOptions) => request<T>('GET', path, undefined, opts),
  /** A plain-text answer (a Markdown report, say). */
  text: (path: string, opts?: RequestOptions) => request<string>('GET', path, undefined, opts, 'text'),
  /** Send a file's bytes as the body (a WAV recording): never the user's words in the URL. */
  upload: <T>(path: string, file: Blob, opts?: RequestOptions) => request<T>('POST', path, file, opts),
  post: <T>(path: string, body?: unknown, opts?: RequestOptions) => request<T>('POST', path, body ?? {}, opts),
  put: <T>(path: string, body: unknown, opts?: RequestOptions) => request<T>('PUT', path, body, opts),
  patch: <T>(path: string, body: unknown, opts?: RequestOptions) => request<T>('PATCH', path, body, opts),
  del: <T>(path: string, opts?: RequestOptions) => request<T>('DELETE', path, undefined, opts),
}

/** True when a request was cancelled on purpose (Stop, leaving the page). */
export const wasAborted = (e: unknown) => e instanceof DOMException && e.name === 'AbortError'

// Said when the chat history changes (a message sent, the chat cleared), so the
// sidebar's "Recent" list can reload.
const CHAT_EVENT = 'contextos-chat'
export const chatChanged = () => window.dispatchEvent(new Event(CHAT_EVENT))
export function onChatChanged(fn: () => void): () => void {
  window.addEventListener(CHAT_EVENT, fn)
  return () => window.removeEventListener(CHAT_EVENT, fn)
}

// The same for the subjects: a scan or an edit can add one.
const SUBJECTS_EVENT = 'contextos-subjects'
export const subjectsChanged = () => window.dispatchEvent(new Event(SUBJECTS_EVENT))
export function onSubjectsChanged(fn: () => void): () => void {
  window.addEventListener(SUBJECTS_EVENT, fn)
  return () => window.removeEventListener(SUBJECTS_EVENT, fn)
}

export type Health = {
  status: string
  version: string
  build: string | null
  system: 'windows' | 'linux' | 'mac' | string
  /** The AI in use: 'none' when it is off, or asked for but not set up right. */
  llm_provider: 'none' | 'gemini' | 'groq'
  llm_model: string | null
  /** Why the AI that was asked for is off, for example a missing key. */
  llm_problem?: string | null
  ocr_available: boolean
  /** The command that installs Tesseract on this kind of computer. */
  ocr_install: string
  watching: boolean
  notifications_available: boolean
  browser_extension: boolean
  extension_folder: string
  port: number
  /** The only port the Chrome extension connects to. */
  extension_port: number
  /** False when the database failed SQLite's check at start. */
  db_ok: boolean
  reminder_days: number[]
  library_root: string
  watch_dirs: string[]
}

export type DocType =
  | 'notes'
  | 'slides'
  | 'assignment'
  | 'question_paper'
  | 'lab'
  | 'project'
  | 'syllabus'
  | 'notice'
  | 'research'
  | 'other'

export type Deadline = {
  id: number
  title: string
  due_at: string | null
  status: 'suggested' | 'todo' | 'done'
}

export type Doc = {
  id: number
  filename: string
  current_path: string
  planned_path: string | null
  destination: string | null
  doc_type: DocType
  subject_id: number | null
  subject: string | null
  subject_color: string | null
  title: string | null
  semester: string | null
  confidence: number
  classified_by: string | null
  /** Why it is sorted there, or left where it is: "the code BCS403 in its name". */
  reason: string | null
  /** Who left the file where it is, if anyone did. */
  left_by: 'kubo' | 'you' | null
  extraction: string | null
  error: string | null
  status: 'new' | 'planned' | 'organized' | 'skipped'
  deadlines: Deadline[]
  updated_at: string
}

/** Every semester and subject in a filtered list, with how many files it holds. */
export type FileGroup = {
  semester: string | null
  subject: string | null
  subject_color: string | null
  count: number
}

export type FilePage = {
  items: Doc[]
  total: number
  offset: number
  limit: number
  groups: FileGroup[]
}

export type ScanReport = {
  found: number
  new: number
  unchanged: number
  duplicates: { path: string; same_as: string }[]
  errors: { path: string; error: string }[]
  used_llm: number
  llm_errors: number
  deadlines: number
  /** Not college work: left where they are. */
  left: number
  /** Already in the plan, sorted anew with what Kubo knows now. */
  again: number
  /** Courses read in a syllabus. */
  courses: number
}

export type ScanStatus = {
  running: boolean
  done: number
  total: number
  current: string
  doing: 'read' | 'ai'
  started_at: string | null
  finished_at: string | null
  report: ScanReport | null
  error: string | null
  pending: number
}

/** A file the student set themself, and how many others followed. */
export type EditedDoc = Doc & { also: number }

/** What Kubo has learned to sort by, and whether it asks the AI about the rest. */
export type Sorter = {
  learned: {
    at: string
    subjects: number
    courses: number
    files: number
    tried: number
    right: number
  } | null
  ask_ai: boolean
  /** The AI it would ask; null when it is off or not set up. */
  ai: string | null
}

export type Folder = { path: string; name: string; files: number; watched: boolean; missing: boolean }

export type Folders = {
  folders: Folder[]
  /** The student has chosen them (until then Kubo looks in Downloads). */
  chosen: boolean
  library: string
  /** Counting stops here: this many files means "or more". */
  count_to: number
}

export type MoveResult = { batch_id: string; moved: number[]; failed: Record<string, string> }

export type Batch = { batch_id: string; count: number; moved_at: string; undone: boolean }

export type Subject = {
  id: number
  name: string
  code: string | null
  aliases: string[]
  semester: string | null
  color: string | null
  documents: number
}

export type TaskStatus = 'suggested' | 'todo' | 'done' | 'dismissed'

export type Step = { id: number; text: string; done: boolean; written_by: string }

export type Task = {
  id: number
  title: string
  notes: string | null
  subject_id: number | null
  subject: string | null
  subject_color: string | null
  due_at: string | null
  days_left: number | null
  status: TaskStatus
  source: 'manual' | 'chat' | 'extracted'
  document_id: number | null
  document_name: string | null
  steps: Step[]
  completed_at: string | null
}

export type Briefing = {
  name: string
  greeting: string
  lines: { text: string; link: string | null; tone: 'info' | 'warn' | 'good' }[]
  counts: Record<string, number>
}

export type ChatAction = { label: string; ok: boolean; url?: string | null }

export type ChatMessage = {
  id: number
  role: 'user' | 'kubo'
  text: string
  created_at: string
  actions: ChatAction[]
  suggestions: string[]
  by: string | null
  feedback?: 'up' | 'down' | null
  correction?: string | null
  tasks: Task[]
  files: Doc[]
}

export type ChatExchange = { user: ChatMessage; reply: ChatMessage }

export type KuboEvent = {
  id: number
  at: string
  source: 'typed' | 'voice' | 'orb'
  text: string
  route: string
  intent: string | null
  actions: { label: string; ok: boolean }[] | null
  outcome: 'ok' | 'failed' | 'unclear' | 'stopped' | 'error'
  total_ms: number
  stages: { stage: string; ms?: number; [key: string]: unknown }[] | null
  ai_requests: number
  feedback: 'up' | 'down' | null
  correction: string | null
  error_id: string | null
}

export type EventPage = {
  items: KuboEvent[]
  total: number
  oldest: string | null
  enabled: boolean
  keep_days: number
  max_rows: number
}

export type Timing = { at: string; method: string; route: string; status: number; ms: number }

export type Diagnostics = {
  version: string
  build: string | null
  system: string
  python: string
  port: number
  started_at: string | null
  ai: {
    provider: string
    model: string | null
    problem?: string | null
    models: { model: string; state: string; seconds_left: number | null }[]
    quota: Record<string, { requests_left: number; requests_per_day: number | null; resets_in: string | null }>
    last_answer: { model: string; at: string } | null
  }
  database: {
    ok: boolean
    detail: string
    size_bytes: number | null
    backups: { name: string; size_bytes: number; modified: string }[]
  }
  events: { count: number; oldest: string | null }
  requests: { count: number; p50_ms: number | null; p95_ms: number | null; slowest_today: Timing[] }
  errors: { at: string; error_id: string; source: string; where: string; kind: string; message: string }[]
  log_file: string
  report: string
}
