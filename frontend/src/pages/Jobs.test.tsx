import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { listJobs } from '../api.ts'
import { NavProvider } from '../nav.tsx'
import Jobs from './Jobs.tsx'

vi.mock('../api.ts', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../api.ts')>()),
  listJobs: vi.fn(),
  getJobFacets: vi.fn().mockResolvedValue({ sources: [], statuses: {} }),
  getJobFields: vi.fn().mockResolvedValue([]),
  getSettings: vi.fn().mockResolvedValue({}),
  getJobActivity: vi.fn().mockResolvedValue({ days: [], undated_rejections: 0 }),
}))

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let container: HTMLDivElement
let root: Root

const box = (label: string) => container.querySelector(`input[aria-label="${label}"]`) as HTMLInputElement
const lastParams = () => vi.mocked(listJobs).mock.lastCall![0]!
const settle = () => act(async () => vi.advanceTimersByTimeAsync(400)) // the list waits for typing to stop

async function type(label: string, value: string) {
  await act(async () => {
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!
    setter.call(box(label), value)
    box(label).dispatchEvent(new Event('input', { bubbles: true }))
  })
  await settle()
}

beforeEach(async () => {
  vi.useFakeTimers()
  sessionStorage.clear()
  vi.mocked(listJobs).mockReset().mockResolvedValue({ total: 0, rows: [] })
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () =>
    root.render(
      <NavProvider>
        <Jobs />
      </NavProvider>,
    ),
  )
})

afterEach(() => {
  act(() => root.unmount())
  container.remove()
  vi.useRealTimers()
})

describe('match score filter', () => {
  it('asks for jobs at or above, at or below, or between the scores typed', async () => {
    await type('Min match %', '70')
    expect(lastParams()).toMatchObject({ min_score: 70 })
    expect(lastParams().max_score).toBeUndefined()

    await type('Max match %', '85')
    expect(lastParams()).toMatchObject({ min_score: 70, max_score: 85 })

    await type('Min match %', '')
    expect(lastParams().min_score).toBeUndefined()
    expect(lastParams()).toMatchObject({ max_score: 85 })
  })

  it('keeps the score to whole numbers from 0 to 100', async () => {
    await type('Min match %', '250')
    expect(box('Min match %').value).toBe('100')
    await type('Max match %', '-7.5')
    expect(box('Max match %').value).toBe('75')
  })

  it('is cleared by Clear filters', async () => {
    await type('Min match %', '70')
    const clear = Array.from(container.querySelectorAll('button')).find((b) => b.textContent === 'Clear filters')!
    await act(async () => clear.click())
    await settle()
    expect(box('Min match %').value).toBe('')
    expect(lastParams().min_score).toBeUndefined()
  })
})
