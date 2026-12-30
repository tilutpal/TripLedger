import React, { useState, useCallback } from "react";
import { useParams, NavLink, Link, useNavigate } from "react-router-dom";
import {
  CalendarDays,
  MapPin,
  ArrowLeft,
  UserPlus,
  Copy,
  Plus,
  ChevronUp,
  ChevronDown,
  Pencil,
  Trash2,
  ExternalLink,
  Users,
  LayoutGrid,
  Route,
  Coins,
  Scale,
  MessagesSquare,
  Images,
  BookOpen,
} from "lucide-react";
import {
  api,
  useLoad,
  useLive,
  day,
  time,
  image,
  name,
  cash,
  minor,
  decimal,
} from "./api";
import {
  useApp,
  Button,
  Budget,
  Charts,
  Modal,
  Status,
  Form,
  Field,
  Empty,
} from "./ui";
import { TripForm } from "./TripForm";
import { Expenses, Settlements } from "./Ledger";
import { Chat, Gallery, Summary } from "./Shared";
const tabs = [
  ["", "Overview", LayoutGrid, Overview],
  ["itinerary", "Itinerary", Route, Itinerary],
  ["expenses", "Expenses", Coins, Expenses],
  ["settlements", "Settlements", Scale, Settlements],
  ["chat", "Chat", MessagesSquare, Chat],
  ["gallery", "Gallery", Images, Gallery],
  ["summary", "Summary", BookOpen, Summary],
];
export default function Trip() {
  const { tid, tab = "" } = useParams(),
    path = "/trips/" + tid;
  const [version, tick] = useState(0);
  const refresh = useCallback(() => tick((v) => v + 1), []);
  const live = useLive(tid, refresh);
  const { data: t, error } = useLoad(path, version);
  const Active = tabs.find((row) => row[0] === tab)?.[3] || Overview;
  if (!t)
    return (
      <main>
        <Link to="/home">Back to trips</Link>
        <Status error={error} />
      </main>
    );
  const change = async (suffix, method = "POST", data) => {
    const res = await api(path + suffix, method, data);
    refresh();
    return res;
  };
  const props = {
    t,
    path,
    version,
    change,
    refresh,
    admin: t.role !== "member",
    write: !t.archived,
  };
  return (
    <main className="stack wide" key={tid}>
      <div className="between">
        <Link className="textlink" to="/home">
          <ArrowLeft size={16} /> My trips
        </Link>
        <small className="row">
          <i className={live ? "live" : "offline"} />
          {live ? "Live updates" : "Reconnecting"}
        </small>
      </div>
      <section
        className="banner"
        style={{
          backgroundImage:
            "linear-gradient(95deg,#082f31ef, #0d38388c 60%,#03383416),url(" +
            image(t.id, t.cover) +
            ")",
        }}
      >
        <span className="tag">{t.status}</span>
        <h1>{t.name}</h1>
        <div className="row">
          <span>
            <MapPin />
            {t.destinations}
          </span>
          <span>
            <CalendarDays />
            {day(t.start)} – {day(t.end)}
          </span>
          <span>
            <Users />
            {t.members.filter((m) => m.active).length}{" "}
            {t.members.filter((m) => m.active).length === 1
              ? "traveler"
              : "travelers"}
          </span>
        </div>
      </section>
      <nav className="tabs">
        {tabs.map(([slug, title, Icon]) => (
          <NavLink key={slug} end to={path + (slug ? "/" + slug : "")}>
            <Icon size={17} />
            {title}
            {slug === "chat" && t.unread > 0 && <b>{t.unread}</b>}
          </NavLink>
        ))}
      </nav>
      <Active {...props} />
    </main>
  );
}
function Overview({ t, admin, write, change, refresh, path }) {
  const [modal, set] = useState();
  const { me, notify } = useApp();
  const go = useNavigate();
  const close = () => set(null);
  const transition = (action, title) => (
    <Button ask={title + "?"} run={() => change("/state/" + action)}>
      {title}
    </Button>
  );
  return (
    <>
      <div className="grid two">
        <section className="panel stack">
          <div className="between">
            <h2>Trip details</h2>
            {admin && write && (
              <button className="secondary" onClick={() => set("edit")}>
                <Pencil />
                Edit
              </button>
            )}
          </div>
          <p>{t.description || "No description yet."}</p>
          <Budget t={t} />
          <small>Planned activities · {cash(t.estimate, t.currency)}</small>
          {admin && (
            <div className="row">
              {!t.completed ? (
                transition("complete", "Complete trip")
              ) : (
                <>
                  {" "}
                  <Link className="btn" to={path + "/summary"}>
                    View report
                  </Link>
                  {write
                    ? transition("archive", "Archive trip")
                    : transition("restore", "Restore trip")}
                </>
              )}
            </div>
          )}
        </section>
        <section className="panel stack">
          <div className="between">
            <h2>Travelers</h2>
            {admin && write && (
              <Button run={async () => set((await change("/invites")).token)}>
                <UserPlus />
                Invite
              </Button>
            )}
          </div>
          {t.members
            .filter((m) => m.active)
            .map((m) => (
              <div key={m.id} className="between">
                <div className="row">
                  <span className="avatar">{m.name[0]}</span>
                  {m.name}
                </div>
                <div className="row">
                  {t.role === "owner" && m.role !== "owner" && write ? (
                    <Button
                      ask="Change this traveler's role?"
                      run={() =>
                        change(
                          "/members/" +
                            m.id +
                            "/" +
                            (m.role === "member" ? "admin" : "member"),
                          "PUT",
                        )
                      }
                    >
                      {m.role === "admin" ? "Make member" : "Make admin"}
                    </Button>
                  ) : (
                    <small>{m.role}</small>
                  )}
                  {t.role === "owner" && m.id !== me.id && (
                    <Button
                      ask={
                        "Make " +
                        m.name +
                        " the owner? You will become an administrator. All outstanding invitations expire."
                      }
                      run={() => change("/owner/" + m.id)}
                    >
                      Transfer ownership
                    </Button>
                  )}
                  {admin &&
                    m.id !== me.id &&
                    m.role !== "owner" &&
                    (t.role === "owner" || m.role === "member") && (
                      <Button
                        ask={
                          "Remove " +
                          m.name +
                          "? Their financial history stays and all outstanding invitations expire."
                        }
                        run={() => change("/members/" + m.id, "DELETE")}
                      >
                        Remove
                      </Button>
                    )}
                </div>
              </div>
            ))}
          {t.role !== "owner" && (
            <Button
              ask="Leave this trip? You will lose access and pending invitation codes will expire. Your shared history stays."
              run={async () => {
                await api(path + "/members/" + me.id, "DELETE");
                go("/home", { replace: true });
              }}
            >
              Leave trip
            </Button>
          )}
        </section>
      </div>
      <h2>Spending breakdown</h2>
      <Charts t={t} />
      <section className="panel stack">
        <h2>Recent activity</h2>
        {t.recent.map((r, i) => (
          <div key={i} className="between">
            <span>
              <b>{name(t, r.user_id)}</b> {r.action}
            </span>
            <small>{time(r.created)}</small>
          </div>
        ))}
      </section>
      {modal === "edit" ? (
        <Modal title="Edit trip" close={close}>
          <TripForm
            trip={t}
            close={() => {
              refresh();
              close();
            }}
          />
        </Modal>
      ) : (
        modal && (
          <Modal title="Invite a traveler" close={close}>
            <div className="stack">
              <p>
                Share this private code with one person. It expires in 72 hours.
              </p>
              <Field
                label="Invitation code"
                value={modal}
                readOnly
                onFocus={(e) => e.target.select()}
              />
              <Button
                run={() => navigator.clipboard.writeText(modal)}
                done="Code copied"
              >
                <Copy />
                Copy code
              </Button>
              <hr />
              <h3>Invite by email</h3>
              <p>
                Send a separate code that only works for the verified address
                below.{" "}
                {me.local_mail && "Local preview saves it in .local/mail."}
              </p>
              <Form
                title="Send invitation"
                submit={async (d) => {
                  await change("/invites", "POST", d);
                  notify("Invitation queued");
                  close();
                }}
              >
                <Field label="Traveler email" name="email" type="email" />
              </Form>
            </div>
          </Modal>
        )
      )}
    </>
  );
}

function Itinerary({ t, path, version, write, change }) {
  const [dateId, pick] = useState(t.days[0].id);
  const id = t.days.some((d) => d.id === dateId) ? dateId : t.days[0].id;
  const { data: items, error } = useLoad(path + "/items?day_id=" + id, version);
  const [item, set] = useState();
  const conflicts =
    items?.filter(
      (i) =>
        i.status !== "Cancelled" &&
        items.some(
          (j) =>
            j.status !== "Cancelled" &&
            j.id !== i.id &&
            j.start < i.end &&
            j.end > i.start,
        ),
    ) || [];
  const remaining = t.budget - t.estimate;
  return (
    <>
      <div className="between">
        <h2>Itinerary</h2>
        {write && (
          <button onClick={() => set({ day_id: id, status: "Planned" })}>
            <Plus />
            Add activity
          </button>
        )}
      </div>
      <div className="days">
        {t.days.map((d, i) => (
          <button
            className={d.id === id ? "" : "secondary"}
            key={d.id}
            onClick={() => pick(d.id)}
          >
            Day {i + 1} · {day(d.date).slice(0, 6)}
          </button>
        ))}
      </div>
      <section className="note stack">
        <b>Member estimates · {cash(t.estimate, t.currency)} planned</b>
        <span>
          {remaining < 0
            ? "Review plans to trim " +
              cash(-remaining, t.currency) +
              " from the estimate."
            : cash(remaining, t.currency) +
              " of your budget is unallocated."}{" "}
          All times and prices are entered by travelers and unverified.
        </span>
        {conflicts.length > 0 && (
          <b role="alert">
            Overlap · Move or reschedule{" "}
            {conflicts.map((i) => i.title).join(", ")}.
          </b>
        )}
      </section>
      {items ? (
        items.length ? (
          items.map((i, idx) => (
            <section className="panel activity" key={i.id}>
              <div>
                <strong>
                  {i.start} – {i.end}
                </strong>
                <small>{i.kind}</small>
              </div>
              <div className="stack">
                <div className="row">
                  <h3>{i.title}</h3>
                  <span className="tag">{i.status}</span>
                </div>
                <span>
                  {i.location && i.location + " · "}
                  {cash(i.estimate, t.currency)}
                </span>
                {i.notes && <p>{i.notes}</p>}
                {i.link && (
                  <a href={i.link} rel="noopener noreferrer" target="_blank">
                    Reference <ExternalLink size={15} />
                  </a>
                )}
                <small>
                  Added by {name(t, i.creator)} · Last edited by{" "}
                  {name(t, i.editor)}
                </small>
              </div>
              {write && (
                <div className="row tools">
                  {["up", "down"].map((dir, j) => (
                    <Button
                      key={dir}
                      aria-label={"Move " + dir}
                      disabled={j ? idx === items.length - 1 : idx === 0}
                      run={() => change("/items/" + i.id + "/move/" + dir)}
                    >
                      {j ? <ChevronDown /> : <ChevronUp />}
                    </Button>
                  ))}
                  <button
                    className="secondary"
                    aria-label="Edit activity"
                    onClick={() => set(i)}
                  >
                    <Pencil />
                  </button>
                  <Button
                    aria-label="Delete activity"
                    ask="Delete this activity?"
                    run={() => change("/items/" + i.id, "DELETE")}
                  >
                    <Trash2 />
                  </Button>
                </div>
              )}
            </section>
          ))
        ) : (
          <Empty>
            No plans for this day yet. Add an activity to get started.
          </Empty>
        )
      ) : (
        <Status error={error} />
      )}
      {item && (
        <Modal
          title={item.id ? "Edit activity" : "Add activity"}
          close={() => set(null)}
        >
          <Form
            title="Save activity"
            submit={async (d) => {
              const day_id = Number(d.day_id);
              await change(
                "/items" + (item.id ? "/" + item.id : ""),
                item.id ? "PUT" : "POST",
                { ...d, day_id, estimate: minor(d.estimate, t.currency) },
              );
              pick(day_id);
              set(null);
            }}
          >
            <Field
              label="Activity title"
              name="title"
              maxLength={120}
              defaultValue={item.title}
            />
            <div className="pair">
              <Field label="Day">
                <select name="day_id" defaultValue={item.day_id}>
                  {t.days.map((d) => (
                    <option value={d.id} key={d.id}>
                      {day(d.date)}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Type">
                <select name="kind" defaultValue={item.kind}>
                  {[
                    "Activity",
                    "Destination",
                    "Transportation",
                    "Accommodation",
                  ].map((x) => (
                    <option key={x}>{x}</option>
                  ))}
                </select>
              </Field>
            </div>
            <Field
              label="Location"
              name="location"
              required={false}
              maxLength={160}
              defaultValue={item.location}
            />
            <div className="pair">
              <Field
                label="Start time"
                type="time"
                name="start"
                defaultValue={item.start || "09:00"}
              />
              <Field
                label="End time"
                type="time"
                name="end"
                defaultValue={item.end || "10:00"}
              />
            </div>
            <div className="pair">
              <Field
                label={"Estimate (" + t.currency + ")"}
                name="estimate"
                inputMode="decimal"
                defaultValue={decimal(item.estimate || 0, t.currency)}
              />
              <Field label="Status">
                <select name="status" defaultValue={item.status}>
                  {["Planned", "Completed", "Cancelled"].map((s) => (
                    <option key={s}>{s}</option>
                  ))}
                </select>
              </Field>
            </div>
            <Field label="Notes & details">
              <textarea
                name="notes"
                defaultValue={item.notes}
                maxLength={2000}
              />
            </Field>
            <Field
              label="Reference link"
              name="link"
              type="url"
              required={false}
              defaultValue={item.link}
            />
          </Form>
        </Modal>
      )}
    </>
  );
}
