import { useState } from 'react'
import Markdown from 'react-markdown'
import { Link, useParams } from 'react-router-dom'
import remarkGfm from 'remark-gfm'
import { Empty, Field, inputStyle, Loaded, PageTitle } from '@/components/ui'
import { usesSampleData } from '@/lib/api'
import { date, issuerName } from '@/lib/format'
import { usePortal } from '@/lib/portal'
import { useDocument, useDocuments } from '@/lib/queries'
import type { BankDocument, DocumentRow } from '@/lib/types'

const matches = (row: DocumentRow, search: string) =>
  `${row.id} ${row.title} ${row.summary}`.toLowerCase().includes(search.trim().toLowerCase())

export function Documents() {
  const { home } = usePortal()
  const [search, setSearch] = useState('')
  const documents = useDocuments()
  return (
    <>
      <PageTitle title="Documents">
        The official manuals, circulars and notices. They decide when money can be frozen, and nobody can change them here.
      </PageTitle>
      <div className="max-w-md">
        <Field label="Search by id or title">
          <input type="search" className={inputStyle} value={search} onChange={(event) => setSearch(event.target.value)} />
        </Field>
      </div>
      <Loaded query={documents}>
        {(rows) => {
          const shown = rows.filter((row) => matches(row, search))
          if (shown.length === 0) {
            return (
              <div className="mt-6">
                <Empty>{search ? 'No document matches your search.' : 'The library is empty.'}</Empty>
              </div>
            )
          }
          return (
            <ul className="mt-4">
              {shown.map((row) => (
                <li key={row.id} className="border-b border-line">
                  <Link to={`${home}/documents/${row.id}`} className="-mx-3 block rounded-md px-3 py-4 hover:bg-wash">
                    <span className="font-bold">{row.id}</span> <span className="font-medium">{row.title}</span>
                    <span className="block text-quiet">
                      {issuerName(row.issuer)}, in force from {date(row.effective)}
                    </span>
                    <span className="block">{row.summary}</span>
                  </Link>
                </li>
              ))}
            </ul>
          )
        }}
      </Loaded>
    </>
  )
}

/** The page already shows the title, and the text begins with it. */
const withoutTitle = (text: string) => text.replace(/^# .*\n+/, '')

function DocumentBody({ document }: { document: BankDocument }) {
  return (
    <article className="max-w-3xl">
      <PageTitle title={`${document.id} ${document.title}`}>
        {issuerName(document.issuer)}. Issued {date(document.issued)}, in force from {date(document.effective)}.
        {document.replaces && ` Replaces ${document.replaces}.`}
      </PageTitle>
      {document.has_pdf && !usesSampleData && (
        <p className="mb-5">
          <a
            href={`/api/documents/${encodeURIComponent(document.id)}/pdf`}
            target="_blank"
            rel="noreferrer"
            className="text-action underline underline-offset-2"
          >
            Open the original PDF
          </a>
        </p>
      )}
      {document.text.startsWith('#') ? (
        <div className="document">
          <Markdown remarkPlugins={[remarkGfm]}>{withoutTitle(document.text)}</Markdown>
        </div>
      ) : (
        // Text copied out of a PDF has line breaks, but no Markdown.
        <p className="leading-relaxed whitespace-pre-line">{document.text}</p>
      )}
    </article>
  )
}

export function DocumentPage() {
  const { id = '' } = useParams()
  const { home } = usePortal()
  const document = useDocument(id)
  return (
    <>
      <Link to={`${home}/documents`} className="mb-4 inline-block text-action underline underline-offset-2">
        All documents
      </Link>
      <Loaded query={document}>{(data) => <DocumentBody document={data} />}</Loaded>
    </>
  )
}
