// Stand-in for each app's `components/LegalPage`, used ONLY by the one-time migration.
// It renders the same text, in the same order, as the app's own LegalPage (title, lede,
// "Last modified", contact, summary cards, table of contents, sections) but as plain
// semantic HTML with classes instead of inline styles, so the shared legal.css can style it.
// The migration compares the text of this output with the text of the app's real page and
// fails if they differ.
import * as Real from '@real-legal'

type Section = { id: string; title: string; children: unknown }
type Summary = { label: string; text: string }

const g = globalThis as unknown as {
  __LEGAL_OPTS: { eyebrow: string; glance: boolean }
  __capture: unknown
}

export const CONTACT: string = (Real as unknown as { CONTACT: string }).CONTACT

// Style objects are ignored: the pages use them as `style={P}`, which renders to nothing.
export const legalStyles = { P: {}, UL: {}, LINK: {} }

export default function LegalPage(props: {
  title: string
  updated?: string
  lede: unknown
  summaries: Summary[]
  sections: Section[]
}) {
  const { title, lede, summaries, sections } = props
  const opts = g.__LEGAL_OPTS
  const updated = props.updated ?? (Real as unknown as { LEGAL_UPDATED?: string }).LEGAL_UPDATED
  g.__capture = { title, updated, contact: CONTACT, summaries }

  return (
    <div className="legal-doc">
      <header className="doc-head">
        <p className="eyebrow">{opts.eyebrow}</p>
        <h1>{title}</h1>
        <div className="lede">{lede as never}</div>
        <dl className="doc-meta">
          <dt>Last modified</dt>
          <dd>{updated}</dd>
          <dt>Contact</dt>
          <dd>
            <a href={`mailto:${CONTACT}`}>{CONTACT}</a>
          </dd>
        </dl>
      </header>

      <section className="glance" aria-label="At a glance">
        {opts.glance ? <h2 className="glance-title">At a glance</h2> : null}
        <div className="glance-grid">
          {summaries.map((summary) => (
            <article key={summary.label} className="glance-card">
              <h3>{summary.label}</h3>
              <p>{summary.text}</p>
            </article>
          ))}
        </div>
      </section>

      <div className="legal-body">
        <nav className="toc" aria-label={`${title} sections`}>
          <p className="toc-title">On this page</p>
          <ol>
            {sections.map((section) => (
              <li key={section.id}>
                <a href={`#${section.id}`}>{section.title}</a>
              </li>
            ))}
          </ol>
        </nav>

        <article className="prose">
          {sections.map((section) => (
            <section key={section.id} id={section.id}>
              <h2>{section.title}</h2>
              {section.children as never}
            </section>
          ))}
        </article>
      </div>
    </div>
  )
}
