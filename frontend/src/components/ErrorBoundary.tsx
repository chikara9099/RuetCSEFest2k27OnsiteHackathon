import { Component, type ReactNode } from 'react'
import { Button } from '@/components/ui'

/** If one page can't draw what the server sent, the menu and the other pages still work. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <div role="alert" className="rounded-md bg-lost/10 px-4 py-6">
        <h1 className="text-xl font-bold text-lost">This page could not be shown</h1>
        <p className="mt-1 mb-4">The records are safe. Try again, or open another page.</p>
        <Button onClick={() => this.setState({ failed: false })}>Try again</Button>
      </div>
    )
  }
}
