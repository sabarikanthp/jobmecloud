import { useEffect, useRef, useState } from 'react'
import {
  fmtDate,
  getJob,
  getPrepRun,
  listJobs,
  listPrepRuns,
  listResumes,
  resumeForJob,
  runPrep,
  type PrepRun,
  type PrepSummary,
  type ResumeEntry,
} from '../api.ts'
import { useNav } from '../nav.tsx'
import { errorText } from './jobFormat.ts'
import PrepResult from './PrepResult.tsx'

// Jobs that are still in play: a closed, skipped or rejected job is not worth preparing for. The ones you are
// actually interviewing for come first, so a long list of New jobs can never push them out of the dropdown.
const ACTIVE_STATUSES = ['Interviewing', 'Offer', 'Applied']
const OTHER_OPEN_STATUSES = ['New', 'Ready']
const POLL_MS = 2000
type Mode = 'job' | 'text'
type Found = { found: boolean; label: string | null; source: string | null; cover_label: string | null } | null
type JobOption = { id: number; employer: string; title: string }

export default function InterviewPrep() {
  const { jobId: routeJob } = useNav()
  const [mode, setMode] = useState<Mode>('job')
  const [jobs, setJobs] = useState<JobOption[]>([])
  const [resumes, setResumes] = useState<ResumeEntry[]>([])
  const [resumeId, setResumeId] = useState('')
  const currentJob = useRef<number | null>(routeJob)
  const [jobId, setJobId] = useState<number | null>(routeJob)
  const [found, setFound] = useState<Found>(null)
  const [text, setText] = useState('')
  const [file, setFile] = useState<File | undefined>()
  const [coverFile, setCoverFile] = useState<File | undefined>()
  const [runs, setRuns] = useState<PrepSummary[]>([])
  const [run, setRun] = useState<PrepRun | null>(null)
  const [starting, setStarting] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const load = (status: string[]) => listJobs({ status, sort: 'employer', limit: 200 })
    Promise.all([load(ACTIVE_STATUSES), load(OTHER_OPEN_STATUSES)])
      .then(async ([active, other]) => {
        const seen = new Set<number>()
        const list: JobOption[] = []
        for (const j of [...active.rows, ...other.rows]) {
          if (!seen.has(j.id)) list.push(j)
          seen.add(j.id)
        }
        if (routeJob !== null && !seen.has(routeJob)) {
          try {
            const j = await getJob(routeJob) // opened from a job page: it may be past the list's limit
            list.unshift({ id: j.id, employer: j.employer, title: j.title })
          } catch {
            /* the dropdown simply does not offer it */
          }
        }
        setJobs(list)
      })
      .catch((e) => setError(errorText(e)))
    listResumes()
      .then((r) => setResumes(r.resumes))
      .catch(() => setResumes([]))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => setJobId(routeJob), [routeJob])

  useEffect(() => {
    currentJob.current = jobId
    setRun(null)
    setFile(undefined)
    setCoverFile(undefined)
    setResumeId('')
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
        if (list[0]) {
          const latest = await getPrepRun(list[0].id)
          if (current) setRun(latest)
        }
      })
      .catch((e) => current && setError(errorText(e)))
    return () => {
      current = false
    }
  }, [jobId])

  // A queued run finishes in a worker, so ask for it again until it is ready or has failed. Leaving the page, or
  // choosing another job, stops the asking; the run itself carries on.
  const waiting = run?.status === 'generating' ? run.id : null
  useEffect(() => {
    if (waiting === null) return
    let live = true
    const timer = setTimeout(async () => {
      try {
        const latest = await getPrepRun(waiting)
        if (!live) return
        setRun(latest)
        if (latest.status !== 'generating' && latest.job_id !== null) setRuns(await listPrepRuns(latest.job_id))
      } catch (e) {
        if (live) setError(errorText(e))
      }
    }, POLL_MS)
    return () => {
      live = false
      clearTimeout(timer)
    }
  }, [waiting, run])

  async function start() {
    setStarting(true)
    setError('')
    const started = jobId
    try {
      const picked = resumeId || undefined
      const queued = await runPrep(mode === 'job' ? { jobId: started!, resumeId: picked, file, coverFile } : { text, resumeId: picked, file, coverFile })
      if (mode === 'job' && currentJob.current !== started) return // the job was changed meanwhile
      setRun(await getPrepRun(queued.id))
      if (mode === 'job') setRuns(await listPrepRuns(started!))
    } catch (e) {
      setError(errorText(e))
    } finally {
      setStarting(false)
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
        <button type="button" className={mode === 'job' ? 'primary' : ''} disabled={starting} onClick={() => setMode('job')}>
          Job
        </button>
        <button type="button" className={mode === 'text' ? 'primary' : ''} disabled={starting} onClick={() => setMode('text')}>
          Paste text
        </button>
      </div>

      <div className="card">
        {mode === 'job' ? (
          <label>
            Which job are you preparing for?
            <select aria-label="Job" value={jobId ?? ''} disabled={starting} onChange={(e) => setJobId(e.target.value ? Number(e.target.value) : null)}>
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

        {mode === 'job' && jobId !== null && found?.found && (
          <p className="help">
            Resume: {found.label}
            {found.source === 'default' && ' (your default; the closest of your resumes may be used)'}
          </p>
        )}
        {missing && <p className="help">No resume found for this job. Upload one to continue.</p>}
        {resumes.length > 1 && !file && (
          <label>
            Resume to use
            <select aria-label="Resume" value={resumeId} onChange={(e) => setResumeId(e.target.value)}>
              <option value="">Automatic</option>
              {resumes.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
            </select>
          </label>
        )}
        <label>
          {missing ? 'Upload a resume' : 'Use a different resume (optional)'}
          <input key={jobId ?? "none"} type="file" accept=".docx,.pdf,.txt,.md" onChange={(e) => setFile(e.target.files?.[0])} />
        </label>
        {mode === 'job' && jobId !== null && found?.cover_label && <p className="help">Cover letter: {found.cover_label}</p>}
        <label>
          Cover letter (optional)
          <input key={`cover-${jobId ?? 'none'}`} type="file" aria-label="Cover letter" accept=".docx,.pdf,.txt,.md" onChange={(e) => setCoverFile(e.target.files?.[0])} />
        </label>
        {mode === 'text' && <p className="help">Without an upload, your default resume is used. This run is not saved.</p>}

        <div className="row">
          <button type="button" className="primary" disabled={!ready || starting || waiting !== null} onClick={() => void start()}>
            {starting || waiting !== null ? 'Preparing…' : run && mode === 'job' ? 'Run again' : 'Run'}
          </button>
        </div>
        {error && <div className="result bad">{error}</div>}
      </div>

      {run && (
        <>
          <p className="muted">
            Resume used: {run.resume_label}
            {run.cover_label && ` · Cover letter used: ${run.cover_label}`}
            {run.job_id === null ? ' · Not saved' : ` · ${fmtDate(run.created_at)}`}
          </p>
          {run.status === 'generating' && (
            <p className="muted">Preparing… This can take a minute. You can leave this page; it keeps going.</p>
          )}
          {run.status === 'error' && <div className="result bad">{run.error || 'Preparing failed. Please try again.'}</div>}
          {run.status === 'ready' && <PrepResult content={run.content} />}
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
                  {r.status === 'generating' && ' · preparing…'}
                  {r.status === 'error' && ' · failed'}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}
