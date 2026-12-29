import React, {
  useState,
  useRef,
  useEffect,
  createContext,
  useContext,
} from "react";
import { Compass, X, LoaderCircle, ArrowRight, Inbox } from "lucide-react";
import { Link } from "react-router-dom";
import { cash } from "./api";

export const AppState = createContext();
export const useApp = () => useContext(AppState);
export function Brand() {
  return (
    <Link to="/" className="brand">
      <Compass size={32} strokeWidth={2.2} />
      TripLedger
    </Link>
  );
}
export function Status({ error }) {
  return error ? (
    <p className="error" role="alert">
      {error}
    </p>
  ) : (
    <p role="status" className="row">
      <LoaderCircle className="spin" />
      Loading…
    </p>
  );
}
export function Empty({ children }) {
  return (
    <div className="empty">
      <Inbox />
      {children}
    </div>
  );
}
export function Field({ label, children, ...props }) {
  return (
    <label>
      {label}
      {children || <input required {...props} />}
    </label>
  );
}
export function Form({
  submit,
  title,
  children,
  className = "",
  disabled = false,
}) {
  const [busy, set] = useState(false),
    [error, fail] = useState("");
  async function handle(e) {
    e.preventDefault();
    if (busy) return;
    set(true);
    fail("");
    try {
      await submit(
        Object.fromEntries(new FormData(e.currentTarget)),
        e.currentTarget,
      );
    } catch (e) {
      fail(e.message);
    } finally {
      set(false);
    }
  }
  return (
    <form onSubmit={handle} className={"stack " + className}>
      {children}
      {error && <Status error={error} />}
      <button disabled={busy || disabled} type="submit">
        {busy ? (
          <LoaderCircle className="spin" />
        ) : (
          <>
            {title}
            <ArrowRight size={17} />
          </>
        )}
      </button>
    </form>
  );
}
export function Modal({ title, children, close }) {
  const ref = useRef(null);
  useEffect(() => {
    const el = ref.current;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog ref={ref} aria-label={title} onCancel={close}>
      <div className="between">
        <h2>{title}</h2>
        <button className="ghost icon" aria-label="Close" onClick={close}>
          <X />
        </button>
      </div>
      {children}
    </dialog>
  );
}
export function Button({
  children,
  run,
  ask,
  done,
  className = "secondary",
  ...props
}) {
  const [busy, set] = useState(false);
  const { notify } = useApp();
  return (
    <button
      className={className}
      {...props}
      disabled={busy || props.disabled}
      onClick={async () => {
        if (busy || (ask && !window.confirm(ask))) return;
        set(true);
        try {
          await run();
          if (done) notify(done);
        } catch (e) {
          notify(e.message, true);
        } finally {
          set(false);
        }
      }}
    >
      {busy ? <LoaderCircle className="spin" /> : children}
    </button>
  );
}
export function Metric({ label, children }) {
  return (
    <div className="metric">
      <small>{label}</small>
      <strong>{children}</strong>
    </div>
  );
}
export function Budget({ t }) {
  return (
    <div>
      <div className="between">
        <strong>{cash(t.total, t.currency)}</strong>
        <small>of {cash(t.budget, t.currency)}</small>
      </div>
      <progress
        max={t.budget || 1}
        value={Math.min(t.total, t.budget || 1)}
        aria-label="Budget spent"
      />
      <small>
        {cash(Math.abs(t.budget - t.total), t.currency)}{" "}
        {t.total > t.budget ? "over budget" : "left"}
      </small>
    </div>
  );
}
export function Chart({ title, entries, c }) {
  const max = Math.max(1, ...entries.map((x) => x[1]));
  return (
    <section className="panel stack">
      <h3>{title}</h3>
      {entries.length ? (
        entries.map(([label, n], i) => (
          <div key={i}>
            <div className="between">
              <span>{label}</span>
              <b>{cash(n, c)}</b>
            </div>
            <progress value={n} max={max} aria-label={label} />
          </div>
        ))
      ) : (
        <small>No expenses recorded.</small>
      )}
    </section>
  );
}
export function Charts({ t }) {
  return (
    <div className="grid three">
      <Chart
        title="By category"
        entries={Object.entries(t.categories)}
        c={t.currency}
      />
      <Chart
        title="Paid by member"
        entries={t.members.map((m) => [m.name, m.paid])}
        c={t.currency}
      />
      <Chart
        title="Daily spending"
        entries={Object.entries(t.trend)}
        c={t.currency}
      />
    </div>
  );
}
export function Pager({ offset, set, length, size = 25 }) {
  return offset || length === size ? (
    <div className="between">
      <button
        className="secondary"
        onClick={() => set(offset - size)}
        disabled={!offset}
      >
        Previous
      </button>
      <button
        className="secondary"
        disabled={length < size}
        onClick={() => set(offset + size)}
      >
        Next
      </button>
    </div>
  ) : null;
}
