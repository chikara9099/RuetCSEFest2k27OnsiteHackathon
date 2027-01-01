import type { BankId } from '@/lib/types'

export const BANK_NAMES: Record<BankId, string> = {
  BCB: 'Byte City Bank',
  DOEL: 'Doel Wallet',
  NEON: 'Neon Bank',
  OHB: 'Old Harbour Bank',
  SKY: 'Skyline Bank',
}
/** Who wrote a document. Anyone else has no authority (CN-01), so their full name is shown as it is. */
export const issuerName = (issuer: string) =>
  issuer === 'CITY' ? 'City Banking Office' : (BANK_NAMES[issuer as BankId] ?? issuer)

export const BANK_IDS = Object.keys(BANK_NAMES) as BankId[]

/** The city lives on Dhaka time, wherever the reader is. */
const clock = new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Dhaka', hour: '2-digit', minute: '2-digit' })
const day = new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Dhaka', day: 'numeric', month: 'short', year: 'numeric' })

export const time = (at: string) => clock.format(new Date(at))
export const date = (at: string | null) => (at ? day.format(new Date(at)) : 'No date')
export const taka = (amount: number) => `${amount.toLocaleString('en-US')} Tk`
export const dollars = (amount: number) => `$${amount.toFixed(amount >= 1 ? 2 : 4)}`
/** A question that only needed a reply never gets a case in the city. */
export const caseName = (row: { city_case_id: string | null }) => row.city_case_id ?? 'No case number'

/** Whole minutes between two city times, never below zero. */
export const minutesUntil = (at: string, now: string) =>
  Math.max(0, Math.round((new Date(at).getTime() - new Date(now).getTime()) / 60_000))

export const plural = (count: number, one: string, many = `${one}s`) => `${count} ${count === 1 ? one : many}`
