import { Button } from '@/components/ui'
import { BANK_NAMES } from '@/lib/format'
import { useSignOut } from '@/lib/queries'
import type { Me } from '@/lib/types'
import { EntryPage } from '@/pages/SignIn'

/** An officer whose bank is waiting or suspended. The page opens by itself after approval, because `me` is polled. */
export function NoAccess({ me }: { me: Me }) {
  const signOut = useSignOut()
  const bank = me.bank ? BANK_NAMES[me.bank] : 'Your bank'
  const suspended = me.bank_status === 'SUSPENDED'
  return (
    <EntryPage title={suspended ? 'Portal suspended' : 'Waiting for approval'}>
      <p>
        {suspended
          ? `An admin has closed the portal for ${bank}. The service still protects your customers.`
          : `We received the request from ${bank}. This page opens by itself when an admin approves it.`}
      </p>
      <Button className="mt-6" onClick={() => signOut.mutate(undefined)}>
        Sign out
      </Button>
    </EntryPage>
  )
}
