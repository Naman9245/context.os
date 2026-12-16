import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import ErrorBoundary from '../components/ErrorBoundary'
import Page from '../components/Page'
import { Notice } from '../components/ui'
import BakeOff from '../components/voice/BakeOff'
import CompareVoices from '../components/voice/CompareVoices'
import ModelList from '../components/voice/ModelList'
import Recorder from '../components/voice/Recorder'
import Results from '../components/voice/Results'
import { voiceApi, type LabState, type VoiceStatus } from '../lib/voiceApi'

/**
 * Settings → Voice lab (F1.1): find Kubo's best voice and ears on this laptop,
 * with your own voice and your own commands, before any becomes the default.
 */
export default function VoiceLab() {
  const [status, setStatus] = useState<VoiceStatus | null>(null)
  const [lab, setLab] = useState<LabState | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(
    () =>
      Promise.all([voiceApi.status(), voiceApi.lab()]).then(
        ([s, l]) => {
          setStatus(s)
          setLab(l)
          setError(null)
        },
        (e) => setError(String(e)),
      ),
    [],
  )

  useEffect(() => {
    void load()
  }, [load])

  const reload = useCallback(() => void load(), [load])
  const names = Object.fromEntries((status?.ears ?? []).map((e) => [e.id, e.name]))

  return (
    <Page title="Voice lab" subtitle="Find the voice and ears that suit you best, tested with your own voice on this laptop.">
      <div className="space-y-10">
        <Link to="/settings" className="text-sm text-stone-500 hover:text-stone-900 dark:hover:text-stone-100">
          Back to Settings
        </Link>
        {error && <Notice tone="bad">{error}</Notice>}
        {status && lab && (
          <>
            <Step n={1} title="Download what to compare" about="Each model asks first, and you can remove it any time.">
              <ErrorBoundary area="panel" label="Voice models">
                <ModelList models={status.models} onChange={reload} />
              </ErrorBoundary>
            </Step>
            <Step
              n={2}
              title="Record your commands"
              about="About 40, the way you really talk to Kubo: Hinglish and English, short and long, with your subjects and apps."
            >
              <ErrorBoundary area="panel" label="Voice lab recorder">
                <Recorder lab={lab} names={names} onChange={reload} />
              </ErrorBoundary>
            </Step>
            <Step n={3} title="Compare voices" about="Hear each voice say the same lines and rate how natural it sounds.">
              <ErrorBoundary area="panel" label="Compare voices">
                <CompareVoices voices={status.voices} lab={lab} onRated={reload} />
              </ErrorBoundary>
            </Step>
            <Step n={4} title="Run the bake-off" about="Every ticked ears hears every recording; every ticked voice says every line, timed.">
              <ErrorBoundary area="panel" label="Bake-off">
                <BakeOff status={status} lab={lab} onChange={reload} />
              </ErrorBoundary>
            </Step>
            <Step n={5} title="Results" about="What was heard right, how fast, and how hard the laptop worked.">
              <ErrorBoundary area="panel" label="Voice lab results">
                <Results lab={lab} status={status} onUsed={reload} />
              </ErrorBoundary>
            </Step>
          </>
        )}
      </div>
    </Page>
  )
}

function Step({ n, title, about, children }: { n: number; title: string; about: string; children: ReactNode }) {
  return (
    <section aria-labelledby={`step-${n}`}>
      <div className="mb-3 flex items-baseline gap-3">
        <span className="font-mono text-sm text-stone-500">{n}</span>
        <div>
          <h2 id={`step-${n}`} className="font-semibold">
            {title}
          </h2>
          <p className="text-sm text-stone-500">{about}</p>
        </div>
      </div>
      {children}
    </section>
  )
}
