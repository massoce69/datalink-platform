import React, { Component, ErrorInfo } from 'react';

interface Props { children: React.ReactNode; }
interface State { hasError: boolean; error: Error | null; }

export default class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false, error: null };

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('[ErrorBoundary]', error, info.componentStack);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '100vh', gap: 16 }}>
          <div style={{ fontSize: 48 }}>⚠️</div>
          <h2 style={{ color: 'var(--color-danger)' }}>Une erreur est survenue</h2>
          <p style={{ color: 'var(--text-muted)', maxWidth: 480, textAlign: 'center' }}>
            {this.state.error?.message ?? 'Erreur inattendue. Rechargez la page ou contactez l\'administrateur.'}
          </p>
          <button className="btn btn-primary" onClick={() => this.setState({ hasError: false, error: null })}>
            Réessayer
          </button>
          <button className="btn btn-ghost" onClick={() => window.location.href = '/'}>
            Retour à l'accueil
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}
