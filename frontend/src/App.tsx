import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Shell } from '@/components/Shell'
import { NotReady } from '@/pages/NotReady'
import { homeOf } from '@/lib/portal'
import { useMe } from '@/lib/queries'
import { Activity } from '@/pages/admin/Activity'
import { Banks } from '@/pages/admin/Banks'
import { CostPage } from '@/pages/admin/CostPage'
import { Learning } from '@/pages/admin/Learning'
import { Overview } from '@/pages/admin/Overview'
import { Freezes } from '@/pages/bank/Freezes'
import { Notices } from '@/pages/bank/Notices'
import { CasePage } from '@/pages/CasePage'
import { Cases } from '@/pages/Cases'
import { DocumentPage, Documents } from '@/pages/Documents'
import { NoAccess } from '@/pages/NoAccess'
import { SignIn, SignUp } from '@/pages/SignIn'

/** Chooses what this person may open. It only hides pages: the server refuses the data by itself. */
function Pages() {
  const { data: me, error, refetch } = useMe()

  if (me === undefined) return error ? <NotReady error={error} onRetry={refetch} /> : <p className="p-8">Loading…</p>
  if (me === null) {
    return (
      <Routes>
        <Route path="/sign-up" element={<SignUp />} />
        <Route path="*" element={<SignIn />} />
      </Routes>
    )
  }
  if (me.role === 'OFFICER' && me.bank_status !== 'APPROVED') return <NoAccess me={me} />

  const isAdmin = me.role === 'ADMIN'
  return (
    <Routes>
      <Route path={homeOf(me)} element={<Shell key={me.id} me={me} />}>
        {isAdmin ? (
          <>
            <Route path="overview" element={<Overview />} />
            <Route path="banks" element={<Banks />} />
            <Route path="activity" element={<Activity />} />
            <Route path="learning" element={<Learning />} />
            <Route path="costs" element={<CostPage />} />
          </>
        ) : (
          <>
            <Route path="freezes" element={<Freezes />} />
            <Route path="notices" element={<Notices />} />
          </>
        )}
        <Route path="cases" element={<Cases />} />
        <Route path="cases/:id" element={<CasePage />} />
        <Route path="documents" element={<Documents />} />
        <Route path="documents/:id" element={<DocumentPage />} />
      </Route>
      <Route path="*" element={<Navigate to={isAdmin ? '/admin/overview' : '/bank/cases'} replace />} />
    </Routes>
  )
}

export function App() {
  return (
    <BrowserRouter>
      <Pages />
    </BrowserRouter>
  )
}
