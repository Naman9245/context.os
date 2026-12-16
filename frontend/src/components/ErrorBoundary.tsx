import { Component, Fragment, useState, type ErrorInfo, type ReactNode } from 'react'
import { errorDetails, reportError } from '../lib/errors'
import { Button } from './ui'

type Area = 'page' | 'part' | 'panel'

type Props = {
  children: ReactNode
  /** page: a whole page. part: one card or group of cards. panel: the sidebar, Kubo's corner panel. */
  area: Area
  /** Names the part in the log and in "Copy details", e.g. "Home: Coming up". */
  label: string
  /** When this changes (a new page), a part that failed gets another go by itself. */
  resetKey?: unknown
}

type State = { error: Error | null; id: string | null; attempt: number }

/**
 * Catches an error while drawing its children, so one broken part never blanks
 * the whole app. It shows a short message with "Try again" (draws the part
 * afresh) and "Copy details" (the error id and message, nothing personal); the
 * error goes to the server's log under the same id.
 */
export default class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null, id: null, attempt: 0 }

  static getDerivedStateFromError(error: Error): Partial<State> {
    return { error }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    const id = reportError(error, `${location.pathname} (${this.props.label})`, info.componentStack ?? '')
    this.setState({ id })
  }

  componentDidUpdate(prev: Props) {
    if (this.state.error && prev.resetKey !== this.props.resetKey) this.retry()
  }

  retry = () => this.setState((s) => ({ error: null, id: null, attempt: s.attempt + 1 }))

  render() {
    const { error, id, attempt } = this.state
    if (!error) return <Fragment key={attempt}>{this.props.children}</Fragment>
    return (
      <Fallback
        area={this.props.area}
        id={id}
        details={id ? errorDetails(id, error, `${location.pathname} (${this.props.label})`) : ''}
        onRetry={this.retry}
      />
    )
  }
}

const WORDS: Record<Area, string> = {
  page: "This page didn't load.",
  part: "This part didn't load.",
  panel: "This didn't load.",
}

function Fallback({
  area,
  id,
  details,
  onRetry,
}: {
  area: Area
  id: string | null
  details: string
  onRetry: () => void
}) {
  const [copied, setCopied] = useState(false)
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(details)
      setCopied(true)
    } catch {
      window.prompt('Copy these details:', details)
    }
  }
  return (
    <div
      role="alert"
      data-testid="error-boundary"
      className={`rounded-2xl border border-red-200 bg-red-50 text-red-900 dark:border-red-900 dark:bg-red-950 dark:text-red-200 ${
        area === 'page' ? 'mx-auto my-10 max-w-lg p-6' : 'p-4'
      }`}
    >
      <p className={`font-semibold ${area === 'page' ? 'text-lg' : ''}`}>{WORDS[area]}</p>
      <p className="mt-1 text-sm">
        Kubo kept a note{id ? ` (error ${id})` : ''}. The rest of ContextOS still works.
      </p>
      <div className="mt-3 flex flex-wrap gap-2">
        <Button variant="primary" onClick={onRetry}>
          Try again
        </Button>
        <Button onClick={copy} disabled={!details}>
          {copied ? 'Copied' : 'Copy details'}
        </Button>
      </div>
    </div>
  )
}
