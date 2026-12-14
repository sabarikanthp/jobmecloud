import { useEffect, useRef, useState } from 'react'
import { fmtDate, getJobActivity, type JobActivity } from '../api.ts'

const MIN_DAYS = 7
const MAX_DAYS = 60
const DEFAULT_DAYS = 14
const STORAGE_KEY = 'jobs.activityDays'

function loadDays(): number {
  const n = Number(localStorage.getItem(STORAGE_KEY))
  return Number.isInteger(n) && n >= MIN_DAYS && n <= MAX_DAYS ? n : DEFAULT_DAYS
}

const shortDate = (iso: string) => fmtDate(iso).replace(/ \d{4}$/, '')

// Applications and rejections per day. `version` changes when a job does, so the counts are fetched again.
export default function ActivityCard({ version }: { version: number }) {
  const [data, setData] = useState<JobActivity | null>(null)
  const [failed, setFailed] = useState(false)
  const [days, setDays] = useState(loadDays)
  const plot = useRef<HTMLDivElement>(null)

  useEffect(() => {
    getJobActivity()
      .then((x) => {
        setData(x)
        setFailed(false)
      })
      .catch(() => setFailed(true))
  }, [version])

  // When the days don't all fit, start at today's end.
  useEffect(() => {
    if (plot.current) plot.current.scrollLeft = plot.current.scrollWidth
  }, [data, days])

  const shown = data?.days.slice(-days) ?? []
  const applied = shown.reduce((sum, d) => sum + d.applied, 0)
  const rejected = shown.reduce((sum, d) => sum + d.rejected, 0)
  const top = Math.max(1, ...shown.map((d) => Math.max(d.applied, d.rejected)))
  const every = Math.ceil(days / 15) // label fewer dates as the range grows

  const bar = (value: number, kind: 'applied' | 'rejected') => (
    <span className={`activity-bar ${kind}`} style={{ height: `${(value / top) * 100}%` }}>
      {value > 0 && <span>{value}</span>}
    </span>
  )

  return (
    <section className="card activity-card" aria-label="Applications and rejections per day">
      <div className="activity-side">
        <div className="activity-legend">
          <span className="applied">Applied {applied}</span>
          <span className="rejected">Rejected {rejected}</span>
        </div>
        <input
          type="range"
          aria-label="Number of days shown"
          min={MIN_DAYS}
          max={MAX_DAYS}
          value={days}
          onChange={(e) => {
            setDays(Number(e.target.value))
            localStorage.setItem(STORAGE_KEY, e.target.value)
          }}
        />
        <div className="muted">
          Last {days} days
          {!!data?.undated_rejections && (
            <span title="Rejected jobs with no rejection date can't be placed on a day.">
              {' '}
              · {data.undated_rejections} undated
            </span>
          )}
        </div>
      </div>
      {failed ? (
        <p className="muted">The daily counts aren't available right now.</p>
      ) : (
        <>
          <div className="activity-plot" ref={plot}>
            <div className="activity-axis" aria-hidden="true">
              <span>{data ? top : ''}</span>
              <span>0</span>
            </div>
            {shown.map((d, n) => {
              const label = `${shortDate(d.date)}: ${d.applied} applied, ${d.rejected} rejected`
              return (
                <div className="activity-day" key={d.date} role="img" aria-label={label} title={label}>
                  <div className="activity-bars">
                    {bar(d.applied, 'applied')}
                    {bar(d.rejected, 'rejected')}
                  </div>
                  <span className="activity-date">{(shown.length - 1 - n) % every === 0 ? shortDate(d.date) : ''}</span>
                </div>
              )
            })}
          </div>
        </>
      )}
    </section>
  )
}
