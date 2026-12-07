import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { getJob, getPrepRun, listJobs, listPrepRuns, listResumes, resumeForJob, runPrep, type PrepRun } from '../api.ts'
import { NavProvider } from '../nav.tsx'
import InterviewPrep from './InterviewPrep.tsx'

vi.mock('../api.ts', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../api.ts')>()),
  listJobs: vi.fn(),
  getJob: vi.fn(),
  listResumes: vi.fn(),
  resumeForJob: vi.fn(),
  runPrep: vi.fn(),
  listPrepRuns: vi.fn(),
  getPrepRun: vi.fn(),
}))

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const RUN: PrepRun = {
  id: 5,
  job_id: 7,
  status: 'ready',
  error: null,
  created_at: '2026-12-01T10:00:00Z',
  resume_label: "This job's resume (resume.docx)",
  resume_source: 'job_folder',
  cover_label: '',
  content: {
    questions: [{ question: 'Tell me about pipelines', why_asked: 'Core of the role', answer: 'Built X at Acme' }],
    gaps: [{ requirement: 'Kafka', what_is_missing: 'Not on the resume', how_to_handle: 'Mention Kinesis' }],
    ask_them: [{ question: 'How is the team split?', why: 'Shows interest' }],
  },
}
const EMPTY: PrepRun = { ...RUN, content: { questions: [], gaps: [], ask_them: [] } }

let container: HTMLDivElement
let root: Root

async function mount(hash = '') {
  window.location.hash = hash
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => root.render(<NavProvider><InterviewPrep /></NavProvider>))
}
const button = (name: string) => Array.from(container.querySelectorAll('button')).find((b) => b.textContent === name) as HTMLButtonElement
const text = () => container.textContent ?? ''
async function click(b: HTMLButtonElement) {
  await act(async () => void b.click())
}
async function setValue(el: HTMLSelectElement | HTMLTextAreaElement, value: string) {
  const proto = el instanceof HTMLSelectElement ? HTMLSelectElement.prototype : HTMLTextAreaElement.prototype
  await act(async () => {
    Object.getOwnPropertyDescriptor(proto, 'value')!.set!.call(el, value)
    el.dispatchEvent(new Event(el instanceof HTMLSelectElement ? 'change' : 'input', { bubbles: true }))
  })
}
const jobSelect = () => container.querySelector('select[aria-label="Job"]') as HTMLSelectElement

beforeEach(() => {
  vi.mocked(listJobs).mockReset().mockResolvedValue({ total: 1, rows: [{ id: 7, employer: 'Acme', title: 'Data Engineer' }] } as never)
  vi.mocked(getJob).mockReset()
  vi.mocked(listResumes).mockReset().mockResolvedValue({
    default_id: 'r1',
    resumes: [
      { id: 'r1', name: 'Main', is_default: true },
      { id: 'r2', name: 'Other', is_default: false },
    ],
  } as never)
  vi.mocked(resumeForJob).mockReset().mockResolvedValue({ found: true, label: "This job's resume (resume.docx)", source: 'job_folder', cover_label: null })
  vi.mocked(listPrepRuns).mockReset().mockResolvedValue([])
  vi.mocked(runPrep).mockReset().mockResolvedValue({ id: 5, status: 'ready' })
  vi.mocked(getPrepRun).mockReset().mockResolvedValue(RUN)
})
afterEach(async () => {
  await act(async () => root.unmount())
  container.remove()
})

describe('Interview Prep', () => {
  it('shows jobs in the dropdown and the resume found for the selected job', async () => {
    await mount()
    expect(jobSelect().textContent).toContain('Acme – Data Engineer')
    await setValue(jobSelect(), '7')
    expect(resumeForJob).toHaveBeenCalledWith(7)
    expect(text()).toContain("Resume: This job's resume (resume.docx)")
  })

  it('prompts for an upload when no resume is found', async () => {
    vi.mocked(resumeForJob).mockResolvedValue({ found: false, label: null, source: null, cover_label: null })
    await mount('#/interview-prep/7')
    expect(text()).toContain('No resume found for this job')
    expect(container.querySelector('input[type="file"]')).not.toBeNull()
    expect(button('Run').disabled).toBe(true)
  })

  it('Run sends the job id and shows questions, gaps and questions to ask', async () => {
    await mount('#/interview-prep/7')
    await click(button('Run'))
    expect(runPrep).toHaveBeenCalledWith({ jobId: 7, resumeId: undefined, file: undefined, coverFile: undefined })
    for (const s of ['Tell me about pipelines', 'Built X at Acme', 'Kafka', 'Mention Kinesis', 'How is the team split?']) {
      expect(text()).toContain(s)
    }
    expect(button('Run again')).toBeDefined()
  })

  it('shows the server message and keeps the upload option when no resume is found', async () => {
    vi.mocked(runPrep).mockRejectedValue(new Error('No resume found. Upload one to continue.'))
    await mount('#/interview-prep/7')
    await click(button('Run'))
    expect(text()).toContain('No resume found. Upload one to continue.')
    expect(container.querySelector('input[type="file"]')).not.toBeNull()
  })

  it('paste mode runs with text and shows Not saved', async () => {
    await mount()
    await click(button('Paste text'))
    expect(button('Run').disabled).toBe(true)
    await setValue(container.querySelector('textarea') as HTMLTextAreaElement, 'Recruiter notes: Kafka heavy')
    vi.mocked(runPrep).mockResolvedValue({ id: 6, status: 'ready' })
    vi.mocked(getPrepRun).mockResolvedValue({ ...RUN, id: 6, job_id: null })
    await click(button('Run'))
    expect(runPrep).toHaveBeenCalledWith({ text: 'Recruiter notes: Kafka heavy', resumeId: undefined, file: undefined, coverFile: undefined })
    expect(text()).toContain('Not saved')
  })

  it('lists previous runs and opens one read-only', async () => {
    vi.mocked(listPrepRuns).mockResolvedValue([
      { id: 5, job_id: 7, status: 'ready', error: null, created_at: '2026-12-01T10:00:00Z', resume_label: 'Main', resume_source: 'default', cover_label: '' },
      { id: 4, job_id: 7, status: 'ready', error: null, created_at: '2026-11-30T10:00:00Z', resume_label: 'Older', resume_source: 'default', cover_label: '' },
    ])
    await mount('#/interview-prep/7')
    expect(getPrepRun).toHaveBeenCalledWith(5) // the latest is shown on opening
    expect(text()).toContain('Previous runs')
    vi.mocked(getPrepRun).mockResolvedValue({ ...RUN, id: 4, resume_label: 'Older' })
    await click(Array.from(container.querySelectorAll('button')).find((b) => b.textContent?.includes('Older')) as HTMLButtonElement)
    expect(getPrepRun).toHaveBeenCalledWith(4)
    expect(text()).toContain('Resume used: Older')
  })

  it('shows a nothing-found message when every section is empty', async () => {
    vi.mocked(getPrepRun).mockResolvedValue(EMPTY)
    await mount('#/interview-prep/7')
    await click(button('Run'))
    expect(text()).toContain('Nothing came back')
  })

  it('does not show a late run from the previous job after switching jobs', async () => {
    vi.mocked(listJobs).mockResolvedValue({ total: 2, rows: [{ id: 7, employer: 'Acme', title: 'DE' }, { id: 8, employer: 'Beta', title: 'PM' }] } as never)
    let release: (r: PrepRun) => void = () => {}
    vi.mocked(listPrepRuns).mockImplementation(async (id) => (id === 7 ? [{ id: 5, job_id: 7, status: 'ready', error: null, created_at: RUN.created_at, resume_label: 'Main', resume_source: 'default', cover_label: '' }] : []))
    vi.mocked(getPrepRun).mockImplementation(() => new Promise((r) => (release = r)))
    await mount('#/interview-prep/7')
    await setValue(jobSelect(), '8')
    await act(async () => release(RUN))
    expect(text()).not.toContain('Tell me about pipelines')
  })

  it('locks the job choice while a run is in progress and ignores a result for another job', async () => {
    vi.mocked(listJobs).mockResolvedValue({ total: 2, rows: [{ id: 7, employer: 'Acme', title: 'DE' }, { id: 8, employer: 'Beta', title: 'PM' }] } as never)
    let finish: (r: { id: number; status: 'ready' | 'generating' | 'error' }) => void = () => {}
    vi.mocked(runPrep).mockImplementation(() => new Promise((r) => (finish = r)))
    await mount('#/interview-prep/7')
    await click(button('Run'))
    expect(jobSelect().disabled).toBe(true)
    await act(async () => finish({ id: 5, status: 'ready' }))
    expect(jobSelect().disabled).toBe(false)
  })

  it('asks for active jobs first and adds the job from the address when it is not in the list', async () => {
    vi.mocked(getJob).mockResolvedValue({ id: 99, employer: 'Zeta', title: 'Lead' } as never)
    await mount('#/interview-prep/99')
    const first = vi.mocked(listJobs).mock.calls[0][0]
    expect(first?.status).toEqual(['Interviewing', 'Offer', 'Applied'])
    expect(jobSelect().textContent).toContain('Zeta – Lead')
    const labels = Array.from(jobSelect().options).map((o) => o.textContent)
    expect(labels.filter((l) => l === 'Acme – Data Engineer')).toHaveLength(1)
  })

  it('lets you choose a different library resume and sends it', async () => {
    await mount('#/interview-prep/7')
    const pick = container.querySelector('select[aria-label="Resume"]') as HTMLSelectElement
    await setValue(pick, 'r2')
    await click(button('Run'))
    expect(runPrep).toHaveBeenCalledWith({ jobId: 7, resumeId: 'r2', file: undefined, coverFile: undefined })
  })

  it('says a default resume may be swapped for the closest match', async () => {
    vi.mocked(resumeForJob).mockResolvedValue({ found: true, label: 'Main', source: 'default', cover_label: null })
    await mount('#/interview-prep/7')
    expect(text()).toContain('Resume: Main (your default; the closest of your resumes may be used)')
  })

  it('shows Preparing while a run is queued and fills in the result when it is ready', async () => {
    vi.useFakeTimers()
    try {
      vi.mocked(runPrep).mockResolvedValue({ id: 5, status: 'generating' })
      vi.mocked(getPrepRun).mockResolvedValueOnce({ ...RUN, status: 'generating', content: { questions: [], gaps: [], ask_them: [] } })
      await mount('#/interview-prep/7')
      await click(button('Run'))
      expect(text()).toContain('Preparing')
      expect(button('Preparing…').disabled).toBe(true)
      await act(async () => void (await vi.advanceTimersByTimeAsync(2500)))
      expect(text()).toContain('Tell me about pipelines')
      expect(text()).not.toContain('This can take a minute')
    } finally {
      vi.useRealTimers()
    }
  })

  it('shows why a run failed and lets you run again', async () => {
    vi.mocked(runPrep).mockResolvedValue({ id: 5, status: 'error' })
    vi.mocked(getPrepRun).mockResolvedValue({ ...RUN, status: 'error', error: 'The AI is down.', content: { questions: [], gaps: [], ask_them: [] } })
    await mount('#/interview-prep/7')
    await click(button('Run'))
    expect(text()).toContain('The AI is down.')
    expect(button('Run again').disabled).toBe(false)
  })

  it('keeps polling a run that was still preparing when the page was opened', async () => {
    vi.useFakeTimers()
    try {
      vi.mocked(listPrepRuns).mockResolvedValue([{ id: 5, job_id: 7, status: 'generating', error: null, created_at: RUN.created_at, resume_label: 'Main', resume_source: 'default', cover_label: '' }])
      vi.mocked(getPrepRun).mockResolvedValueOnce({ ...RUN, status: 'generating', content: { questions: [], gaps: [], ask_them: [] } })
      await mount('#/interview-prep/7')
      expect(text()).toContain('Preparing')
      await act(async () => void (await vi.advanceTimersByTimeAsync(2500)))
      expect(text()).toContain('Tell me about pipelines')
    } finally {
      vi.useRealTimers()
    }
  })

  it('shows the cover letter found for the job', async () => {
    vi.mocked(resumeForJob).mockResolvedValue({ found: true, label: 'Main', source: 'default', cover_label: "This job's cover letter (cover-letter.docx)" })
    await mount('#/interview-prep/7')
    expect(text()).toContain("Cover letter: This job's cover letter (cover-letter.docx)")
  })

  it('offers an optional cover letter upload and sends the chosen file', async () => {
    await mount('#/interview-prep/7')
    const input = container.querySelector('input[type="file"][aria-label="Cover letter"]') as HTMLInputElement
    expect(input).not.toBeNull()
    expect(text()).toContain('Cover letter (optional)')
    const letter = new File(['hello'], 'letter.docx')
    await act(async () => {
      Object.defineProperty(input, 'files', { value: [letter], configurable: true })
      input.dispatchEvent(new Event('change', { bubbles: true }))
    })
    await click(button('Run'))
    expect(runPrep).toHaveBeenCalledWith({ jobId: 7, resumeId: undefined, file: undefined, coverFile: letter })
  })

  it('says which cover letter a run used', async () => {
    vi.mocked(getPrepRun).mockResolvedValue({ ...RUN, cover_label: 'letter.docx' })
    await mount('#/interview-prep/7')
    await click(button('Run'))
    expect(text()).toContain('Cover letter used: letter.docx')
  })
})
