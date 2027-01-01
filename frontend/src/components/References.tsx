import { Link } from 'react-router-dom'
import { usePortal } from '@/lib/portal'
import { useDocuments } from '@/lib/queries'

/** A document opens if it is in this reader's library. Another bank's rule is named, but not linked. Evidence ids stay text, because the city keeps the records behind them. */
export function References({ documents, evidence }: { documents: string[]; evidence: string[] }) {
  const { home } = usePortal()
  const library = useDocuments().data
  if (documents.length + evidence.length === 0) return null
  return (
    <p className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-sm text-quiet">
      {documents.length > 0 && (
        <span>
          Rule:{' '}
          {documents.map((id, index) => (
            <span key={id}>
              {index > 0 && ', '}
              {library?.some((document) => document.id === id) ? (
                <Link to={`${home}/documents/${id}`} className="text-action underline underline-offset-2">
                  {id}
                </Link>
              ) : (
                id
              )}
            </span>
          ))}
        </span>
      )}
      {evidence.length > 0 && <span>Evidence: {evidence.join(', ')}</span>}
    </p>
  )
}
