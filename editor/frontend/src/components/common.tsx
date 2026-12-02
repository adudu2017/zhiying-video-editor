import {
  createContext,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
  type InputHTMLAttributes,
} from "react";
import { errorMessage } from "../api";
import { Icon } from "./Icon";

export function Brand() {
  return (
    <a href="/" className="brand">
      <span className="brand-logo" role="img" aria-label="知映 Logo" />
      知映 <small>轻剪工作台</small>
    </a>
  );
}
export function PageHeader({ page }: { page: string }) {
  return (
    <header className="topbar">
      <Brand />
      <nav style={{ marginLeft: "auto" }}>
        {[
          ["/drafts", "草稿箱"],
          ["/library", "成品库"],
          ["/tasks", "任务"],
          ["/", "返回剪辑"],
        ].map(([href, label]) => (
          <a
            key={href}
            className="button"
            href={href}
            aria-current={page === href ? "page" : undefined}
          >
            {label}
          </a>
        ))}
      </nav>
    </header>
  );
}
export function useNotice() {
  const [notice, setNotice] = useState("");
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);
  return {
    notice,
    notify: (s: string) => {
      setNotice(s);
      clearTimeout(timer.current);
      timer.current = setTimeout(() => setNotice(""), 6000);
    },
  };
}
export function Toast({ message }: { message: string }) {
  return (
    <div id="toast" role="status" hidden={!message}>
      {message}
    </div>
  );
}
type DialogSpec = { title: string; body: ReactNode; onClose?: () => void };
interface DialogApi {
  open: (title: string, body: ReactNode) => void;
  close: () => void;
  confirm: (title: string, message: string) => Promise<boolean>;
}
const DialogContext = createContext<DialogApi | null>(null);
export function DialogProvider({ children }: { children: ReactNode }) {
  const [spec, setSpec] = useState<DialogSpec | null>(null),
    ref = useRef<HTMLDialogElement>(null),
    current = useRef(spec);
  current.current = spec;
  const close = () => {
    current.current?.onClose?.();
    setSpec(null);
  };
  useEffect(() => {
    const el = ref.current;
    if (spec && !el?.open) el?.showModal();
    else if (!spec && el?.open) el.close();
    return () => {};
  }, [spec]);
  useEffect(
    () => () => {
      current.current?.onClose?.();
    },
    [],
  );
  const api: DialogApi = {
    open: (title, body) => setSpec({ title, body }),
    close,
    confirm: (title, message) =>
      new Promise((resolve) =>
        setSpec({
          title,
          onClose: () => resolve(false),
          body: (
            <>
              <p className="hint">{message}</p>
              <div className="dialog-actions">
                <button
                  id="confirm-no"
                  onClick={() => {
                    resolve(false);
                    setSpec(null);
                  }}
                >
                  取消
                </button>
                <button
                  id="confirm-yes"
                  className="primary"
                  onClick={() => {
                    resolve(true);
                    setSpec(null);
                  }}
                >
                  确认继续
                </button>
              </div>
            </>
          ),
        }),
      ),
  };
  return (
    <DialogContext.Provider value={api}>
      {children}
      <dialog
        id="dialog"
        ref={ref}
        onCancel={(e) => {
          e.preventDefault();
          close();
        }}
      >
        <div className="dialog-header">
          <h2 id="dialog-title">{spec?.title}</h2>
          <button id="close-dialog" onClick={close} aria-label="关闭弹窗">
            <Icon name="close" />
          </button>
        </div>
        <div id="dialog-body">{spec?.body}</div>
      </dialog>
    </DialogContext.Provider>
  );
}
export function useDialog() {
  const value = useContext(DialogContext);
  if (!value) throw Error("Dialog provider missing");
  return value;
}
export function AsyncButton({
  action,
  children,
  ...props
}: { action: () => Promise<unknown>; children: ReactNode } & Omit<
  React.ButtonHTMLAttributes<HTMLButtonElement>,
  "onClick"
>) {
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  return (
    <>
      <button
        {...props}
        disabled={props.disabled || busy}
        onClick={() => {
          setBusy(true);
          setError("");
          void action()
            .catch((e) => setError(errorMessage(e)))
            .finally(() => setBusy(false));
        }}
      >
        {busy ? "处理中…" : children}
      </button>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </>
  );
}
export function trimText(text: string, maximum: number) {
  return text.slice(0, maximum).replace(/[\uD800-\uDBFF]$/, "");
}
export function NumberInput({
  value,
  onCommit,
  ...props
}: { value: number; onCommit: (value: number) => void } & Omit<
  InputHTMLAttributes<HTMLInputElement>,
  "value" | "onChange"
>) {
  const [text, setText] = useState(String(Number(value.toFixed(2))));
  useEffect(() => setText(String(Number(value.toFixed(2)))), [value]);
  const commit = () => {
    try {
      onCommit(text.trim() === "" ? NaN : Number(text));
    } finally {
      setText(String(Number(value.toFixed(2))));
    }
  };
  return (
    <input
      {...props}
      type="number"
      value={text}
      onChange={(e) => {
        if (e.target.value.length <= 20) setText(e.target.value);
      }}
      onBlur={commit}
      onKeyDown={(e) => {
        if (e.key === "Enter") e.currentTarget.blur();
      }}
    />
  );
}
export function NameInput({
  value,
  onCommit,
  ...props
}: { value: string; onCommit: (value: string) => void } & Omit<
  InputHTMLAttributes<HTMLInputElement>,
  "value" | "onChange"
>) {
  const [text, setText] = useState(value);
  useEffect(() => setText(value), [value]);
  return (
    <input
      {...props}
      maxLength={100}
      value={text}
      onChange={(e) => setText(e.target.value)}
      onBlur={() => {
        onCommit(text.trim());
        if (!text.trim()) setText(value);
      }}
      onKeyDown={(e) => {
        if (e.key === "Enter") e.currentTarget.blur();
      }}
    />
  );
}
export function Pagination({
  page,
  pages,
  onPage,
}: {
  page: number;
  pages: number;
  onPage: (page: number) => void;
}) {
  return (
    <div className="pagination">
      <button
        id="prev-page"
        disabled={page <= 1}
        onClick={() => onPage(page - 1)}
      >
        上一页
      </button>
      <span id="page-label">
        {page} / {pages}
      </span>
      <button
        id="next-page"
        disabled={page >= pages}
        onClick={() => onPage(page + 1)}
      >
        下一页
      </button>
    </div>
  );
}
