import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { getPrepRun, listJobs, listPrepRuns, resumeForJob, runPrep, type PrepRun } from '../api.ts'
import { NavProvider } from '../nav.tsx'
import InterviewPrep from './InterviewPrep.tsx'

vi.mock('../api.ts', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../api.ts')>()),
  listJobs: vi.fn(),
  resumeForJob: vi.fn(),
  runPrep: vi.fn(),
  listPrepRuns: vi.fn(),
  getPrepRun: vi.fn(),
}))

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const RUN: PrepRun = {
  id: 5,
  created_at: '2026-12-01T10:00:00Z',
  resume_label: "This job's resume (resume.docx)",
  resume_source: 'job_folder',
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
  vi.mocked(resumeForJob).mockReset().mockResolvedValue({ found: true, label: "This job's resume (resume.docx)", source: 'job_folder' })
  vi.mocked(listPrepRuns).mockReset().mockResolvedValue([])
  vi.mocked(runPrep).mockReset().mockResolvedValue(RUN)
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
    vi.mocked(resumeForJob).mockResolvedValue({ found: false, label: null, source: null })
    await mount('#/interview-prep/7')
    expect(text()).toContain('No resume found for this job')
    expect(container.querySelector('input[type="file"]')).not.toBeNull()
    expect(button('Run').disabled).toBe(true)
  })

  it('Run sends the job id and shows questions, gaps and questions to ask', async () => {
    await mount('#/interview-prep/7')
    await click(button('Run'))
    expect(runPrep).toHaveBeenCalledWith({ jobId: 7, file: undefined })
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
    vi.mocked(runPrep).mockResolvedValue({ ...RUN, id: null })
    await click(button('Run'))
    expect(runPrep).toHaveBeenCalledWith({ text: 'Recruiter notes: Kafka heavy', file: undefined })
    expect(text()).toContain('Not saved')
  })

  it('lists previous runs and opens one read-only', async () => {
    vi.mocked(listPrepRuns).mockResolvedValue([
      { id: 5, created_at: '2026-12-01T10:00:00Z', resume_label: 'Main', resume_source: 'default' },
      { id: 4, created_at: '2026-11-30T10:00:00Z', resume_label: 'Older', resume_source: 'default' },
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
    vi.mocked(runPrep).mockResolvedValue(EMPTY)
    await mount('#/interview-prep/7')
    await click(button('Run'))
    expect(text()).toContain('Nothing came back')
  })
})
