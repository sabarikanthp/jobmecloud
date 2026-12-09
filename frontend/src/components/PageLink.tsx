import type { ReactNode } from 'react'
import { routeHash, type Page } from '../route.ts'

// A real link to one of the app's pages (or a job's Interview Prep). A plain click opens it here; right click, Ctrl or
// Cmd + click, or middle click opens it in a new tab, because every page has an address of its own.
export default function PageLink({
  page,
  jobId = null,
  className = 'link',
  current = false,
  children,
}: {
  page: Page
  jobId?: number | null
  className?: string
  current?: boolean
  children: ReactNode
}) {
  return (
    <a className={className} href={routeHash(page, jobId)} aria-current={current ? 'page' : undefined}>
      {children}
    </a>
  )
}
