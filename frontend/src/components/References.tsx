import { Link } from 'react-router-dom'
import { usePortal } from '@/lib/portal'
import { useDocuments } from '@/lib/queries'

/** Opens in this portal if it is in this reader's library. Another bank's rule is named, but not linked. */
export function DocumentLink({ id }: { id: string }) {
  const { home } = usePortal()
  const library = useDocuments().data
  if (!library?.some((document) => document.id === id)) return <>{id}</>
  return (
    <Link to={`${home}/documents/${id}`} className="text-action underline underline-offset-2">
      {id}
    </Link>
  )
}

/** Evidence ids stay text, because the city keeps the records behind them. */
export function References({ documents, evidence }: { documents: string[]; evidence: string[] }) {
  if (documents.length + evidence.length === 0) return null
  return (
    <p className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-sm text-quiet">
      {documents.length > 0 && (
        <span>
          Rule:{' '}
          {documents.map((id, index) => (
            <span key={id}>
              {index > 0 && ', '}
              <DocumentLink id={id} />
            </span>
          ))}
        </span>
      )}
      {evidence.length > 0 && <span>Evidence: {evidence.join(', ')}</span>}
    </p>
  )
}
