import { useState } from 'react'
import { Badge, Button, Empty, Loaded, PageTitle, Problem, Table } from '@/components/ui'
import { BANK_STATUSES } from '@/lib/labels'
import { usePortal } from '@/lib/portal'
import { useBanks, useSetBankAccess } from '@/lib/queries'
import type { BankRow } from '@/lib/types'

function AccessButton({ bank }: { bank: BankRow }) {
  const [asking, setAsking] = useState(false)
  const setAccess = useSetBankAccess()
  const change = (action: 'approve' | 'suspend') =>
    setAccess.mutate({ bank: bank.id, action }, { onSuccess: () => setAsking(false) })

  if (bank.status === 'NOT_SIGNED_UP') return <span className="text-quiet">Nothing to approve yet</span>
  return (
    <div className="flex flex-wrap gap-2">
      {bank.status !== 'APPROVED' && (
        <Button look="main" disabled={setAccess.isPending} onClick={() => change('approve')}>
          {bank.status === 'SUSPENDED' ? 'Open again' : 'Approve'}
        </Button>
      )}
      {bank.status === 'APPROVED' && !asking && <Button onClick={() => setAsking(true)}>Suspend</Button>}
      {bank.status === 'APPROVED' && asking && (
        <>
          <Button look="danger" disabled={setAccess.isPending} onClick={() => change('suspend')}>
            Yes, suspend
          </Button>
          <Button onClick={() => setAsking(false)}>Cancel</Button>
        </>
      )}
      <Problem error={setAccess.error} />
    </div>
  )
}

export function Banks() {
  const { run } = usePortal()
  // Approving must work before the first run, so an empty run id is allowed here.
  const banks = useBanks(run?.id ?? '')
  return (
    <>
      <PageTitle title="Banks">
        Approve a bank to open its portal. Suspending closes only the portal: the service still protects the bank’s customers.
      </PageTitle>
      <Loaded query={banks}>
        {(rows) =>
          rows.length === 0 ? (
            <Empty>No banks yet.</Empty>
          ) : (
            <Table head={['Bank', 'Portal', 'Officer', 'This run', 'Change access']}>
              {rows.map((bank) => (
                <tr key={bank.id}>
                  <td className="font-bold">{bank.name}</td>
                  <td data-label="Portal">
                    <Badge tone={BANK_STATUSES[bank.status].tone}>{BANK_STATUSES[bank.status].text}</Badge>
                  </td>
                  <td data-label="Officer">
                    {bank.officer ? (
                      <span>
                        {bank.officer.name}
                        <span className="block text-sm text-quiet">{bank.officer.email}</span>
                      </span>
                    ) : (
                      <span className="text-quiet">None</span>
                    )}
                  </td>
                  <td data-label="This run">
                    <span>
                      {bank.connected ? 'Connected' : 'Not connected'}
                      <span className="block text-sm text-quiet">
                        Cases: {bank.cases}. Failures: {bank.failures}.
                      </span>
                    </span>
                  </td>
                  <td>
                    <AccessButton bank={bank} />
                  </td>
                </tr>
              ))}
            </Table>
          )
        }
      </Loaded>
    </>
  )
}
