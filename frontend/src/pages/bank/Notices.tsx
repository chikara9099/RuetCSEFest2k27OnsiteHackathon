import { type FormEvent, useState } from 'react'
import { Button, Empty, Field, inputStyle, Loaded, PageTitle, Problem, Section } from '@/components/ui'
import { date, time } from '@/lib/format'
import { useNotices, useRemoveNotice, useSaveNotice } from '@/lib/queries'
import type { Notice } from '@/lib/types'

function NoticeForm({ notice, onDone }: { notice?: Notice; onDone?: () => void }) {
  const [title, setTitle] = useState(notice?.title ?? '')
  const [body, setBody] = useState(notice?.body ?? '')
  const save = useSaveNotice()

  function submit(event: FormEvent) {
    event.preventDefault()
    save.mutate(
      { id: notice?.id, title, body },
      {
        onSuccess: () => {
          setTitle('')
          setBody('')
          onDone?.()
        },
      },
    )
  }

  return (
    <form onSubmit={submit} className="max-w-2xl space-y-4">
      <Field label="Title">
        <input className={inputStyle} required maxLength={120} value={title} onChange={(event) => setTitle(event.target.value)} />
      </Field>
      <Field label="Message" hint="Write it as you would tell a customer, with the day and the hours.">
        <textarea
          className={inputStyle}
          rows={3}
          required
          maxLength={1000}
          value={body}
          onChange={(event) => setBody(event.target.value)}
        />
      </Field>
      <Problem error={save.error} />
      <div className="flex gap-2">
        <Button type="submit" look="main" disabled={save.isPending || !title.trim() || !body.trim()}>
          {notice ? 'Replace notice' : 'Add notice'}
        </Button>
        {onDone && <Button onClick={onDone}>Cancel</Button>}
      </div>
    </form>
  )
}

function NoticeItem({ notice }: { notice: Notice }) {
  const [mode, setMode] = useState<'read' | 'edit' | 'remove'>('read')
  const remove = useRemoveNotice()

  if (mode === 'edit') {
    return (
      <li className="border-b border-line py-5">
        <NoticeForm notice={notice} onDone={() => setMode('read')} />
      </li>
    )
  }
  return (
    <li className="flex flex-wrap items-start justify-between gap-4 border-b border-line py-5">
      <div className="max-w-2xl min-w-0">
        <h3 className="text-lg font-bold">{notice.title}</h3>
        <p className="whitespace-pre-line">{notice.body}</p>
        <p className="mt-1 text-sm text-quiet">
          Added {date(notice.created_at)}, {time(notice.created_at)}
        </p>
        <Problem error={remove.error} />
      </div>
      {mode === 'remove' ? (
        <div className="flex gap-2">
          <Button look="danger" disabled={remove.isPending} onClick={() => remove.mutate(notice.id)}>
            Yes, remove it
          </Button>
          <Button onClick={() => setMode('read')}>Keep it</Button>
        </div>
      ) : (
        <div className="flex gap-2">
          <Button onClick={() => setMode('edit')}>Replace</Button>
          <Button onClick={() => setMode('remove')}>Remove</Button>
        </div>
      )}
    </li>
  )
}

export function Notices() {
  const notices = useNotices()
  return (
    <>
      <PageTitle title="Notices">
        Short messages from your bank, such as new opening hours. The next answer to a customer uses them at once. A notice can
        never allow a freeze.
      </PageTitle>
      <Loaded query={notices}>
        {(rows) =>
          rows.length === 0 ? (
            <Empty>You have no notices. Add the first one below.</Empty>
          ) : (
            <ul>
              {rows.map((notice) => (
                <NoticeItem key={notice.id} notice={notice} />
              ))}
            </ul>
          )
        }
      </Loaded>
      <div className="mt-10">
        <Section title="Add a notice">
          <NoticeForm />
        </Section>
      </div>
    </>
  )
}
