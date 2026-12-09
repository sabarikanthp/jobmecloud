import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { getModels, getSettings, saveSettings, type ProviderOut } from '../api.ts'
import ModelsPanel from './ModelsPanel.tsx'

vi.mock('../api.ts', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../api.ts')>()),
  getModels: vi.fn(),
  getSettings: vi.fn(),
  saveSettings: vi.fn(),
}))

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const PROVIDERS = [{ id: 'anthropic', kind: 'anthropic', label: 'Anthropic' }] as unknown as ProviderOut[]
const INFO = {
  steps: [{ id: 'score', label: 'Scoring matches', help: 'Rates fit.' }],
  recommended: { anthropic: ['claude-sonnet-5-5', 'claude-haiku-5-5', 'claude-opus-5-5'], openai_compatible: [] },
  local_note: '',
}
let container: HTMLDivElement
let root: Root

beforeEach(async () => {
  vi.mocked(getModels).mockReset().mockResolvedValue(INFO)
  vi.mocked(getSettings).mockReset().mockResolvedValue({ steps: {} } as never)
  vi.mocked(saveSettings).mockReset().mockResolvedValue(undefined as never)
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () =>
    root.render(<ModelsPanel providers={PROVIDERS} savedSteps={{ score: { provider_id: 'anthropic', model: 'claude-haiku-5-5' } }} onSaved={() => {}} />),
  )
})
afterEach(async () => {
  await act(async () => root.unmount())
  container.remove()
})

const select = () => container.querySelector('select[aria-label="Scoring matches model"]') as HTMLSelectElement
async function choose(value: string) {
  await act(async () => {
    Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value')!.set!.call(select(), value)
    select().dispatchEvent(new Event('change', { bubbles: true }))
  })
}
const save = () => Array.from(container.querySelectorAll('button')).find((b) => b.textContent === 'Save models')!

describe('model picker', () => {
  it('lists the current model first, then the suggestions, then Other', () => {
    const labels = Array.from(select().options).map((o) => o.textContent)
    expect(labels).toEqual(['claude-haiku-5-5 (current)', 'claude-sonnet-5-5', 'claude-opus-5-5', 'Other…'])
    expect(select().value).toBe('claude-haiku-5-5')
  })

  it('picking Sonnet and saving stores it', async () => {
    await choose('claude-sonnet-5-5')
    await act(async () => void save().click())
    expect(saveSettings).toHaveBeenCalledWith(expect.objectContaining({ steps: { score: { provider_id: 'anthropic', model: 'claude-sonnet-5-5' } } }))
  })

  it('Other shows a box for any model name', async () => {
    expect(container.querySelector('input[aria-label="Scoring matches model name"]')).toBeNull()
    await choose('__other__')
    const box = container.querySelector('input[aria-label="Scoring matches model name"]') as HTMLInputElement
    await act(async () => {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(box, 'my-model-1')
      box.dispatchEvent(new Event('input', { bubbles: true }))
    })
    await act(async () => void save().click())
    expect(saveSettings).toHaveBeenCalledWith(expect.objectContaining({ steps: { score: { provider_id: 'anthropic', model: 'my-model-1' } } }))
  })
})
