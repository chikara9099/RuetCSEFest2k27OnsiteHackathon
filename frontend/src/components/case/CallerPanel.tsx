import { usesSampleData } from '@/lib/api'
import { time } from '@/lib/format'
import type { CaseDetail } from '@/lib/types'

function Quote({ title, text }: { title: string; text: string }) {
  return (
    <div className="mt-4">
      <h3 className="font-bold">{title}</h3>
      <p className="mt-1 whitespace-pre-line">{text}</p>
    </div>
  )
}

/** Only the caller's own bank receives these fields. For everyone else the server sends none of them. */
export function CallerPanel({ detail }: { detail: CaseDetail }) {
  return (
    <>
      {detail.messages.map((message) => (
        <div key={message.id} className="mb-5">
          <p className="font-bold">
            {message.customer_name}, {time(message.at)}
          </p>
          <blockquote className="mt-1 rounded-md bg-wash px-4 py-3 whitespace-pre-line">{message.text}</blockquote>
          {message.files.map((file) =>
            usesSampleData ? (
              <p key={file.id} className="mt-2 text-quiet">
                File: {file.name} (not in the sample data)
              </p>
            ) : (
              <a
                key={file.id}
                href={`/api/files/${encodeURIComponent(file.id)}?case_id=${encodeURIComponent(detail.id)}`}
                target="_blank"
                rel="noreferrer"
                className="mt-2 block text-action underline underline-offset-2"
              >
                Open {file.name}
              </a>
            ),
          )}
          {message.reply && <Quote title="Our reply" text={message.reply} />}
        </div>
      ))}
      {detail.message_to_caller && <Quote title="What we told the caller" text={detail.message_to_caller} />}
      {detail.report_to_bank && <Quote title="Report to the bank" text={detail.report_to_bank} />}
    </>
  )
}
