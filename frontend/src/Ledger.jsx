import React, { useState, useRef } from "react";
import {
  Pencil,
  Trash2,
  Plus,
  History,
  ReceiptText,
  Check,
} from "lucide-react";
import {
  useApp,
  Modal,
  Pager,
  Form,
  Field,
  Empty,
  Status,
  Button,
  Budget,
} from "./ui";
import {
  cash,
  decimal,
  minor,
  useLoad,
  today,
  time,
  day,
  name,
  upload,
  image,
} from "./api";

export const categories = [
  "Transportation",
  "Accommodation",
  "Food",
  "Activities",
  "Shopping",
  "Miscellaneous",
];
export function BillForm({ t, path, change, bill, close }) {
  const { me, notify } = useApp();
  const c = t.currency;
  const active = t.members.filter(
    (m) => m.active !== false || (bill.id && m.id in bill.participants),
  );
  const payers = t.members.filter(
    (m) => m.active !== false || m.id === bill.payer,
  );
  const [method, choose] = useState(bill.method || "equal");
  const [ids, set] = useState(
    active
      .filter((m) => !bill.id || m.id in bill.participants)
      .map((m) => m.id),
  );
  const key = useRef(crypto.randomUUID());
  const [saved, remember] = useState();
  async function submit(d) {
    let entry = saved;
    if (!entry) {
      const participants = {};
      for (const id of ids)
        participants[id] =
          method === "equal"
            ? 1
            : minor(d["share" + id], method === "exact" ? c : "percent");
      const total = Object.values(participants).reduce(
        (s, n) => s + BigInt(n),
        0n,
      );
      const amount = minor(d.amount, c);
      if (!amount) throw Error("Enter a positive amount");
      if (method === "exact" && total !== BigInt(amount))
        throw Error("Shares must equal " + cash(amount, c));
      if (method === "percentage" && total !== 10000n)
        throw Error("Percentages must total 100%");
      const payload = {
        key: key.current,
        version: bill.version || 0,
        title: d.title,
        amount,
        date: d.date,
        payer: Number(d.payer),
        method,
        participants,
        category: d.category,
        description: d.description,
      };
      entry = await change(
        "/expenses" + (bill.id ? "/" + bill.id : ""),
        bill.id ? "PUT" : "POST",
        payload,
      );
      remember(entry);
    }
    if (d.receipt?.size)
      try {
        await upload(path, d.receipt, "receipt", "", entry.id);
      } catch (e) {
        throw Error(
          "Expense saved. " +
            e.message +
            ". Replace or clear the receipt and retry.",
        );
      }
    notify("Expense saved");
    close();
  }
  return (
    <Form
      title={saved ? "Retry receipt" : "Save expense"}
      submit={submit}
      disabled={!ids.length}
    >
      <fieldset disabled={!!saved} className="stack">
        <Field
          label="Expense title"
          name="title"
          maxLength={120}
          defaultValue={bill.title}
        />
        <div className="pair">
          <Field
            label={"Amount (" + c + ")"}
            inputMode="decimal"
            name="amount"
            defaultValue={bill.id ? decimal(bill.amount, c) : ""}
          />
          <Field
            label="Date"
            type="date"
            name="date"
            defaultValue={bill.date || today()}
          />
        </div>
        <div className="pair">
          <Field label="Paid by">
            <select name="payer" defaultValue={bill.payer || me.id}>
              {payers.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name}
                  {m.active === false ? " (former member)" : ""}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Category">
            <select name="category" defaultValue={bill.category || "Food"}>
              {categories.map((cat) => (
                <option key={cat}>{cat}</option>
              ))}
            </select>
          </Field>
        </div>
        <Field label="Split method">
          <select value={method} onChange={(e) => choose(e.target.value)}>
            <option value="equal">Equal</option>
            <option value="exact">Exact amounts</option>
            <option value="percentage">Percentage</option>
          </select>
        </Field>
        <div className="note stack">
          <b>Participants</b>
          {active.map((m) => (
            <div className="between" key={m.id}>
              <label className="row">
                <input
                  type="checkbox"
                  checked={ids.includes(m.id)}
                  onChange={(e) =>
                    set(
                      e.target.checked
                        ? [...ids, m.id]
                        : ids.filter((id) => id !== m.id),
                    )
                  }
                />
                {m.name}
                {m.active === false ? " (former member)" : ""}
              </label>
              {method !== "equal" && ids.includes(m.id) && (
                <input
                  key={method}
                  className="short"
                  name={"share" + m.id}
                  placeholder={method === "percentage" ? "%" : c}
                  aria-label={"Share for " + m.name}
                  required
                  inputMode="decimal"
                  defaultValue={
                    bill.method === method && m.id in bill.participants
                      ? decimal(
                          bill.participants[m.id],
                          method === "percentage" ? "percent" : c,
                        )
                      : ""
                  }
                />
              )}
            </div>
          ))}
        </div>
        <Field label="Description (optional)">
          <textarea
            name="description"
            defaultValue={bill.description}
            maxLength={2000}
          />
        </Field>
      </fieldset>
      <Field
        label="Receipt image (optional)"
        type="file"
        name="receipt"
        accept="image/jpeg,image/png,image/webp"
        required={false}
      />
    </Form>
  );
}

function Revisions({ t, path, id }) {
  const [offset, set] = useState(0);
  const { data, error } = useLoad(
    path + "/expenses/" + id + "/history?offset=" + offset,
  );
  return data ? (
    <div className="stack">
      {data.map((r) => (
        <section className="note" key={r.id}>
          <strong>
            {name(t, r.user_id)} {r.action}
          </strong>
          <p>
            {time(r.created)} · {r.details.title} ·{" "}
            {cash(r.details.amount, t.currency)} · {r.details.method}
          </p>
          {Object.entries(r.details.shares).map(([id, n]) => (
            <small key={id}>
              {name(t, +id)} {cash(n, t.currency)} ·{" "}
            </small>
          ))}
        </section>
      ))}
      <Pager offset={offset} set={set} length={data.length} />
    </div>
  ) : (
    <Status error={error} />
  );
}

export function Expenses(props) {
  const { t, path, version, admin, write, change, refresh } = props;
  const { me } = useApp();
  const [bill, edit] = useState(),
    [history, view] = useState(),
    [offset, set] = useState(0);
  const { data, error } = useLoad(path + "/expenses?offset=" + offset, version);
  return (
    <>
      <div className="between">
        <h2>Expenses</h2>
        {write && (
          <button onClick={() => edit({})}>
            <Plus />
            Add expense
          </button>
        )}
      </div>
      <section className="panel">
        <Budget t={t} />
      </section>
      {data ? (
        <>
          {!data.length && <Empty>No expenses on this page.</Empty>}
          {data.map((e) => (
            <section key={e.id} className="panel stack">
              <div className="between">
                <div className="row">
                  <i className="tile">
                    <ReceiptText />
                  </i>
                  <div>
                    <h3>{e.title}</h3>
                    <small>
                      {e.category} · {day(e.date)} · Paid by {name(t, e.payer)}
                    </small>
                  </div>
                </div>
                <strong>{cash(e.amount, t.currency)}</strong>
              </div>
              {e.description && <p>{e.description}</p>}
              <div className="between">
                <div className="row">
                  <span className="tag">{e.method}</span>
                  {Object.entries(e.shares).map(([id, n]) => (
                    <small key={id}>
                      {name(t, +id)} · {cash(n, t.currency)}
                    </small>
                  ))}
                </div>
                <div className="row tools">
                  {e.receipt && (
                    <a
                      href={image(t.id, e.receipt)}
                      target="_blank"
                      rel="noreferrer"
                    >
                      Receipt
                    </a>
                  )}
                  <button
                    className="secondary"
                    aria-label="Expense history"
                    onClick={() => view(e.id)}
                  >
                    <History />
                  </button>
                  {write && (admin || me.id === e.creator) && (
                    <>
                      <button
                        className="secondary"
                        aria-label="Edit expense"
                        onClick={() => edit(e)}
                      >
                        <Pencil />
                      </button>
                      <Button
                        aria-label="Delete expense"
                        ask="Delete this expense and recalculate balances?"
                        run={() =>
                          change(
                            "/expenses/" + e.id + "?version=" + e.version,
                            "DELETE",
                          )
                        }
                      >
                        <Trash2 />
                      </Button>
                    </>
                  )}
                </div>
              </div>
            </section>
          ))}
          <Pager offset={offset} set={set} length={data.length} />
        </>
      ) : (
        <Status error={error} />
      )}
      {bill && (
        <Modal
          title={bill.id ? "Edit expense" : "Add expense"}
          close={() => edit(null)}
        >
          <BillForm
            {...props}
            bill={bill}
            close={() => {
              edit(null);
              refresh();
              set(0);
            }}
          />
        </Modal>
      )}
      {history && (
        <Modal title="Expense history" close={() => view(null)}>
          <Revisions t={t} path={path} id={history} />
        </Modal>
      )}
    </>
  );
}

export function Suggestions({ t, canRecord, change }) {
  const { me } = useApp();
  return (
    <section className="panel stack">
      <h3>Recommended settlements</h3>
      <small>
        Record only amounts already settled outside TripLedger. No money moves
        here.
      </small>
      {t.suggestions.length ? (
        t.suggestions.map((s) => (
          <div key={s.sender + "-" + s.recipient} className="between">
            <span>
              {name(t, s.sender)} → {name(t, s.recipient)} ·{" "}
              <strong>{cash(s.amount, t.currency)}</strong>
            </span>
            {canRecord &&
              (t.role !== "member" ||
                [s.sender, s.recipient].includes(me.id)) && (
                <Button
                  run={() =>
                    change("/settlements", "POST", {
                      ...s,
                      key: crypto.randomUUID(),
                    })
                  }
                  ask="Confirm that this amount was already settled outside TripLedger?"
                  done="Settlement recorded"
                >
                  <Check />
                  Record as settled
                </Button>
              )}
          </div>
        ))
      ) : (
        <p>All settled.</p>
      )}
    </section>
  );
}
export function Settlements({ t, write, change, path, version }) {
  const [offset, set] = useState(0);
  const { data, error } = useLoad(
    path + "/settlements?offset=" + offset,
    version,
  );
  return (
    <>
      <h2>Balances</h2>
      <div className="panel tablewrap">
        <table>
          <thead>
            <tr>
              {["Traveler", "Paid", "Share", "Net settled", "Balance"].map(
                (l) => (
                  <th key={l}>{l}</th>
                ),
              )}
            </tr>
          </thead>
          <tbody>
            {t.members.map((m) => (
              <tr key={m.id}>
                <th>{m.name}</th>
                {[m.paid, m.share, m.settled, m.net].map((v, i) => (
                  <td key={i}>{cash(v, t.currency)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        <small>
          A negative balance means you owe the group. A positive balance means
          you’re owed.
        </small>
      </div>
      <Suggestions t={t} change={change} canRecord={write} />
      <section className="panel stack">
        <h3>Recorded settlements</h3>
        {data ? (
          <>
            {data.length ? (
              data.map((s) => (
                <div key={s.id} className="between">
                  <span>
                    {name(t, s.sender)} → {name(t, s.recipient)} ·{" "}
                    {cash(s.amount, t.currency)}
                  </span>
                  <small>
                    Recorded by {name(t, s.creator)} · {time(s.created)}
                  </small>
                </div>
              ))
            ) : (
              <small>No recorded settlements.</small>
            )}
            <Pager offset={offset} set={set} length={data.length} />
          </>
        ) : (
          <Status error={error} />
        )}
      </section>
    </>
  );
}
