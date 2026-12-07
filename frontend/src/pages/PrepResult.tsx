import type { PrepContent } from '../api.ts'

function CopyButton({ text }: { text: string }) {
  return (
    <button type="button" className="link" onClick={() => void navigator.clipboard?.writeText(text)}>
      Copy
    </button>
  )
}

function Section({ title, empty, copy, children }: { title: string; empty: boolean; copy: string; children: React.ReactNode }) {
  return (
    <section className="card">
      <div className="row">
        <h3>{title}</h3>
        {!empty && <CopyButton text={copy} />}
      </div>
      {empty ? <p className="muted">Nothing for this section.</p> : children}
    </section>
  )
}

// One prep run: likely questions with answers from the resume, gaps, and questions to ask the interviewer.
export default function PrepResult({ content }: { content: PrepContent }) {
  const { questions, gaps, ask_them } = content
  if (!questions.length && !gaps.length && !ask_them.length) {
    return <p className="muted">Nothing came back. Try again, or check that the job description has enough detail.</p>
  }
  return (
    <div>
      <Section
        title="Likely questions"
        empty={!questions.length}
        copy={questions.map((q) => `Q: ${q.question}\nA: ${q.answer}`).join('\n\n')}
      >
        <ol>
          {questions.map((q, i) => (
            <li key={i}>
              <strong>{q.question}</strong>
              <div className="help">{q.why_asked}</div>
              <p>{q.answer}</p>
            </li>
          ))}
        </ol>
      </Section>
      <Section
        title="Gaps to be ready for"
        empty={!gaps.length}
        copy={gaps.map((g) => `${g.requirement}: ${g.what_is_missing} How to handle: ${g.how_to_handle}`).join('\n\n')}
      >
        <ul>
          {gaps.map((g, i) => (
            <li key={i}>
              <strong>{g.requirement}</strong>
              <div>{g.what_is_missing}</div>
              <div className="help">{g.how_to_handle}</div>
            </li>
          ))}
        </ul>
      </Section>
      <Section title="Questions to ask them" empty={!ask_them.length} copy={ask_them.map((a) => a.question).join('\n')}>
        <ul>
          {ask_them.map((a, i) => (
            <li key={i}>
              <strong>{a.question}</strong>
              <div className="help">{a.why}</div>
            </li>
          ))}
        </ul>
      </Section>
    </div>
  )
}
