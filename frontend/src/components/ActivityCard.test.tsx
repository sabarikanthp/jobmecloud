import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { getJobActivity } from '../api.ts'
import ActivityCard from './ActivityCard.tsx'

vi.mock('../api.ts', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../api.ts')>()),
  getJobActivity: vi.fn(),
}))

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

// 60 days ending 14 Dec 2026: one application on the first of them, two today, one rejection yesterday.
const DAYS = Array.from({ length: 60 }, (_, n) => ({
  date: new Date(Date.UTC(2026, 9, 16 + n)).toISOString().slice(0, 10),
  applied: n === 0 ? 1 : n === 59 ? 2 : 0,
  rejected: n === 58 ? 1 : 0,
}))

let container: HTMLDivElement
let root: Root

async function mount() {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => root.render(<ActivityCard version={0} />))
}

const slider = () => container.querySelector('input[type="range"]') as HTMLInputElement

async function slide(to: number) {
  await act(async () => {
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!
    setter.call(slider(), String(to))
    slider().dispatchEvent(new Event('input', { bubbles: true }))
  })
}

beforeEach(() => {
  localStorage.clear()
  vi.mocked(getJobActivity).mockReset().mockResolvedValue({ days: DAYS, undated_rejections: 3 })
})

afterEach(() => {
  act(() => root.unmount())
  container.remove()
})

describe('ActivityCard', () => {
  it('shows the last 14 days with totals and the undated count', async () => {
    await mount()
    expect(container.querySelectorAll('.activity-day')).toHaveLength(14)
    expect(container.textContent).toContain('Applied 2')
    expect(container.textContent).toContain('Rejected 1')
    expect(container.textContent).toContain('3 undated')
    expect(container.querySelector('[aria-label="14 Dec: 2 applied, 0 rejected"]')).not.toBeNull()
  })

  it('widens the range with the slider, without asking again, and remembers it', async () => {
    await mount()
    await slide(60)
    expect(container.querySelectorAll('.activity-day')).toHaveLength(60)
    expect(container.textContent).toContain('Applied 3')
    expect(getJobActivity).toHaveBeenCalledTimes(1)
    expect(localStorage.getItem('jobs.activityDays')).toBe('60')
  })

  it('says so when the counts cannot be loaded', async () => {
    vi.mocked(getJobActivity).mockRejectedValue(new Error('offline'))
    await mount()
    expect(container.textContent).toContain("aren't available")
  })
})
