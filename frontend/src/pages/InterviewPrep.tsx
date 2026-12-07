import { useEffect, useState } from 'react'
import {
  fmtDate,
  getPrepRun,
  listJobs,
  listPrepRuns,
  resumeForJob,
  runPrep,
  type JobRow,
  type PrepRun,
  type PrepSummary,
} from '../api.ts'
import { useNav } from '../nav.tsx'
import { errorText } from './jobFormat.ts'
import PrepResult from './PrepResult.tsx'

// Jobs that are still in play: a closed, skipped or rejected job is not worth preparing for.
const OPEN_STATUSES = ['New', 'Ready', 'Applied', 'Interviewing', 'Offer']
type Mode = 'job' | 'text'
type Found = { found: boolean; label: string | null } | null

export default function InterviewPrep() {
  const { jobId: routeJob } = useNav()
  const [mode, setMode] = useState<Mode>('job')
  const [jobs, setJobs] = useState<JobRow[]>([])
  const [jobId, setJobId] = useState<number | null>(routeJob)
  const [found, setFound] = useState<Found>(null)
  const [text, setText] = useState('')
  const [file, setFile] = useState<File | undefined>()
  const [runs, setRuns] = useState<PrepSummary[]>([])
  const [run, setRun] = useState<PrepRun | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    listJobs({ status: OPEN_STATUSES, sort: 'employer', limit: 200 })
      .then((r) => setJobs(r.rows))
      .catch((e) => setError(errorText(e)))
  }, [])

  useEffect(() => setJobId(routeJob), [routeJob])

  useEffect(() => {
    setRun(null)
    setRuns([])
    setFound(null)
    setError('')
    if (jobId === null) return
    let current = true
    Promise.all([resumeForJob(jobId), listPrepRuns(jobId)])
      .then(async ([f, list]) => {
        if (!current) return
        setFound(f)
        setRuns(list)
        if (list[0]) setRun(await getPrepRun(list[0].id))
      })
      .catch((e) => current && setError(errorText(e)))
    return () => {
      current = false
    }
  }, [jobId])

  async function start() {
    setBusy(true)
    setError('')
    try {
      const result = await runPrep(mode === 'job' ? { jobId: jobId!, file } : { text, file })
      setRun(result)
      if (mode === 'job') setRuns(await listPrepRuns(jobId!))
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  async function open(id: number) {
    try {
      setRun(await getPrepRun(id))
    } catch (e) {
      setError(errorText(e))
    }
  }

  const missing = mode === 'job' && jobId !== null && found !== null && !found.found
  const ready = mode === 'job' ? jobId !== null && !(missing && !file) : text.trim() !== ''

  return (
    <section>
      <h1>Interview Prep</h1>
      <div className="row">
        <button type="button" className={mode === 'job' ? 'primary' : ''} onClick={() => setMode('job')}>
          Job
        </button>
        <button type="button" className={mode === 'text' ? 'primary' : ''} onClick={() => setMode('text')}>
          Paste text
        </button>
      </div>

      <div className="card">
        {mode === 'job' ? (
          <label>
            Which job are you preparing for?
            <select aria-label="Job" value={jobId ?? ''} onChange={(e) => setJobId(e.target.value ? Number(e.target.value) : null)}>
              <option value="">Choose a job…</option>
              {jobs.map((j) => (
                <option key={j.id} value={j.id}>
                  {j.employer} – {j.title}
                </option>
              ))}
            </select>
          </label>
        ) : (
          <label>
            Paste the job description, a recruiter's message, or your own notes
            <textarea rows={8} value={text} onChange={(e) => setText(e.target.value)} />
          </label>
        )}

        {mode === 'job' && jobId !== null && found?.found && <p className="help">Resume: {found.label}</p>}
        {missing && <p className="help">No resume found for this job. Upload one to continue.</p>}
        <label>
          {missing ? 'Upload a resume' : 'Use a different resume (optional)'}
          <input type="file" accept=".docx,.pdf,.txt,.md" onChange={(e) => setFile(e.target.files?.[0])} />
        </label>
        {mode === 'text' && <p className="help">Without an upload, your default resume is used. This run is not saved.</p>}

        <div className="row">
          <button type="button" className="primary" disabled={!ready || busy} onClick={() => void start()}>
            {busy ? 'Preparing…' : run && mode === 'job' ? 'Run again' : 'Run'}
          </button>
        </div>
        {error && <div className="result bad">{error}</div>}
      </div>

      {run && (
        <>
          <p className="muted">
            Resume used: {run.resume_label}
            {run.id === null ? ' · Not saved' : ` · ${fmtDate(run.created_at)}`}
          </p>
          <PrepResult content={run.content} />
        </>
      )}

      {mode === 'job' && runs.length > 0 && (
        <div className="card">
          <h3>Previous runs</h3>
          <ul>
            {runs.map((r) => (
              <li key={r.id}>
                <button type="button" className="link" onClick={() => void open(r.id)}>
                  {fmtDate(r.created_at)} · {r.resume_label}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}
