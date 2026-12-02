import { Component, StrictMode, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { DialogProvider } from "./components/common";
import { Workbench } from "./editor/Workbench";
import { Collections } from "./pages/Collections";
import { LocalCompute } from "./components/LocalCompute";
import "./styles/theme.less";
import "../../static/form-limits.js";
class ErrorBoundary extends Component<
  { children: ReactNode },
  { error: string }
> {
  state = { error: "" };
  static getDerivedStateFromError(error: Error) {
    return { error: error.message };
  }
  render() {
    return this.state.error ? (
      <main className="library-page">
        <h1>页面加载遇到问题</h1>
        <p role="alert">{this.state.error}</p>
        <button onClick={() => location.reload()}>重新加载</button>
      </main>
    ) : (
      this.props.children
    );
  }
}
const path = location.pathname.replace(/\/$/, "") || "/",
  page =
    path === "/drafts"
      ? "drafts"
      : path === "/library"
        ? "library"
        : path === "/tasks"
          ? "tasks"
          : null;
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ErrorBoundary>
      <DialogProvider>
        <LocalCompute>
          {page ? <Collections kind={page} /> : <Workbench />}
        </LocalCompute>
      </DialogProvider>
    </ErrorBoundary>
  </StrictMode>,
);
