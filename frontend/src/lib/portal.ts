import { useOutletContext } from 'react-router-dom'
import type { Me, Run } from '@/lib/types'

/** What the shell gives to every page inside it. `home` is /admin or /bank, because both share the case pages. */
export type Portal = { me: Me; run: Run | undefined; home: '/admin' | '/bank' }

export const homeOf = (me: Me): Portal['home'] => (me.role === 'ADMIN' ? '/admin' : '/bank')
export const usePortal = () => useOutletContext<Portal>()
