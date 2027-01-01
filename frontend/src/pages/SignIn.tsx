import { type FormEvent, type ReactNode, useState } from 'react'
import { Link } from 'react-router-dom'
import { Sunset } from '@/components/Sunset'
import { Button, Field, inputStyle, Problem } from '@/components/ui'
import { usesSampleData } from '@/lib/api'
import { BANK_IDS, BANK_NAMES } from '@/lib/format'
import { useSignIn, useSignUp } from '@/lib/queries'

export function EntryPage({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="grid min-h-dvh md:grid-cols-2">
      <div className="sky flex flex-col overflow-hidden">
        <div className="relative p-8 md:p-12">
          <p className="text-4xl leading-tight font-bold md:text-5xl">CiverBank</p>
          <p className="mt-4 max-w-md text-lg text-white/85">
            Stolen money moves between banks in minutes. This service follows it, asks the right bank to hold it, and shows you why.
          </p>
        </div>
        <Sunset className="mt-auto h-56 w-full shrink-0 md:h-[min(40vw,60vh)]" />
      </div>
      <main className="flex items-center p-8 md:p-12">
        <div className="w-full max-w-sm">
          <h1 className="mb-6 text-3xl font-bold">{title}</h1>
          {children}
        </div>
      </main>
    </div>
  )
}

function LoginFields({ email, password, onEmail, onPassword, isNew }: {
  email: string
  password: string
  onEmail: (value: string) => void
  onPassword: (value: string) => void
  isNew: boolean
}) {
  return (
    <>
      <Field label={isNew ? 'Work email' : 'Email or username'}>
        <input
          type={isNew ? 'email' : 'text'}
          autoComplete={isNew ? 'email' : 'username'}
          autoCapitalize="none"
          required
          className={inputStyle}
          value={email}
          onChange={(event) => onEmail(event.target.value)}
        />
      </Field>
      <Field label="Password" hint={isNew ? 'At least 10 characters.' : undefined}>
        <input
          type="password"
          autoComplete={isNew ? 'new-password' : 'current-password'}
          required
          minLength={isNew ? 10 : undefined}
          className={inputStyle}
          value={password}
          onChange={(event) => onPassword(event.target.value)}
        />
      </Field>
    </>
  )
}

export function SignIn() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const signIn = useSignIn()

  function submit(event: FormEvent) {
    event.preventDefault()
    signIn.mutate({ email, password })
  }

  return (
    <EntryPage title="Sign in">
      <form onSubmit={submit} className="space-y-4">
        <LoginFields email={email} password={password} onEmail={setEmail} onPassword={setPassword} isNew={false} />
        <Problem error={signIn.error} />
        <Button type="submit" look="main" className="w-full" disabled={signIn.isPending}>
          Sign in
        </Button>
      </form>
      <p className="mt-6">
        New bank?{' '}
        <Link to="/sign-up" className="text-action underline underline-offset-2">
          Sign up
        </Link>
      </p>
      {usesSampleData && (
        <p className="mt-6 rounded-md bg-free/10 px-4 py-3 text-free">
          Sample mode. Use admin@sample.test, bcb@sample.test or neon@sample.test, with the password sample-only.
        </p>
      )}
    </EntryPage>
  )
}

export function SignUp() {
  const [bank, setBank] = useState('')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const signUp = useSignUp()

  function submit(event: FormEvent) {
    event.preventDefault()
    signUp.mutate({ bank, name, email, password })
  }

  return (
    <EntryPage title="Sign up your bank">
      <form onSubmit={submit} className="space-y-4">
        <Field label="Bank">
          <select required className={inputStyle} value={bank} onChange={(event) => setBank(event.target.value)}>
            <option value="">Choose your bank</option>
            {BANK_IDS.map((id) => (
              <option key={id} value={id}>
                {BANK_NAMES[id]}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Your name">
          <input
            autoComplete="name"
            required
            maxLength={100}
            className={inputStyle}
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
        </Field>
        <LoginFields email={email} password={password} onEmail={setEmail} onPassword={setPassword} isNew />
        <Problem error={signUp.error} />
        <Button type="submit" look="main" className="w-full" disabled={signUp.isPending}>
          Sign up
        </Button>
      </form>
      <p className="mt-6">
        Already have an account?{' '}
        <Link to="/sign-in" className="text-action underline underline-offset-2">
          Sign in
        </Link>
      </p>
    </EntryPage>
  )
}
