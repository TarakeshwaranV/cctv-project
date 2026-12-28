import React from "react";
import { AlertTriangle, RefreshCw } from "lucide-react";

interface State {
  hasError: boolean;
  message: string;
}

export class ErrorBoundary extends React.Component<
  { children: React.ReactNode },
  State
> {
  state: State = { hasError: false, message: "" };

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, message: error.message };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="flex min-h-screen items-center justify-center bg-ops-bg p-6 text-slate-200">
          <div className="max-w-md rounded-2xl border border-red-500/40 bg-ops-panel p-6 shadow-crit">
            <div className="mb-3 flex items-center gap-2 text-red-400">
              <AlertTriangle className="h-5 w-5" />
              <h2 className="text-base font-semibold">Dashboard Render Error</h2>
            </div>
            <p className="mb-4 font-mono text-xs text-slate-400">
              {this.state.message || "An unexpected UI error occurred."}
            </p>
            <button
              onClick={() => window.location.reload()}
              className="inline-flex items-center gap-2 rounded-lg bg-cyan-500/20 px-4 py-2 text-xs font-medium text-cyan-200 ring-1 ring-cyan-500/40 hover:bg-cyan-500/30"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Reload Ops Console
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
