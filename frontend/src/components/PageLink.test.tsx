import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, describe, expect, it } from 'vitest'
import JobLink from './JobLink.tsx'
import PageLink from './PageLink.tsx'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let container: HTMLDivElement
let root: Root

async function mount(ui: React.ReactNode) {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => root.render(ui))
}
afterEach(async () => {
  await act(async () => root.unmount())
  container.remove()
})

describe('links to pages', () => {
  it('a page link is a real address, so it can be opened in a new tab', async () => {
    await mount(<PageLink page="Follow-ups">See all</PageLink>)
    expect(container.querySelector('a')!.getAttribute('href')).toBe('#/follow-ups')
  })

  it('the current page is marked, and Interview Prep can name a job', async () => {
    await mount(
      <>
        <PageLink page="Today" className="nav-item active" current>
          Today
        </PageLink>
        <PageLink page="Interview Prep" jobId={7}>
          Prep
        </PageLink>
      </>,
    )
    const [a, b] = Array.from(container.querySelectorAll('a'))
    expect(a.getAttribute('aria-current')).toBe('page')
    expect(b.getAttribute('href')).toBe('#/interview-prep/7')
    expect(b.hasAttribute('aria-current')).toBe(false)
  })

  it('a job link points at the job', async () => {
    await mount(<JobLink id={12}>Acme</JobLink>)
    expect(container.querySelector('a')!.getAttribute('href')).toBe('#/jobs/12')
  })
})
