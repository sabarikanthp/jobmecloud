import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { getUser, saveUser, type UserProfile } from '../api.ts'
import AboutYouSection from './AboutYouSection.tsx'

vi.mock('../api.ts', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../api.ts')>()),
  getUser: vi.fn(),
  saveUser: vi.fn(),
}))

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const USER: UserProfile = { name: 'A', email: 'a@x.com', phone: '', location: '', linkedin_url: '', links: [], fit_context: ['US citizen'] }
let container: HTMLDivElement
let root: Root

beforeEach(async () => {
  vi.mocked(getUser).mockReset().mockResolvedValue(USER)
  vi.mocked(saveUser).mockReset().mockImplementation(async (u) => u)
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => root.render(<AboutYouSection mode="wizard" />))
})
afterEach(async () => {
  await act(async () => root.unmount())
  container.remove()
})

const box = () => container.querySelector('textarea[placeholder^="US citizen"]') as HTMLTextAreaElement

describe('About you: what the fit score should know', () => {
  it('shows the saved items one per line and saves edits one item per line, without blanks', async () => {
    expect(box().value).toBe('US citizen')
    await act(async () => {
      Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value')!.set!.call(box(), 'US citizen\n\n Can obtain a Secret clearance \n')
      box().dispatchEvent(new Event('input', { bubbles: true }))
    })
    const save = Array.from(container.querySelectorAll('button')).find((b) => /save/i.test(b.textContent ?? ''))!
    await act(async () => void save.click())
    expect(saveUser).toHaveBeenCalledWith(expect.objectContaining({ fit_context: ['US citizen', 'Can obtain a Secret clearance'] }))
  })
})
