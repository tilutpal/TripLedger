import React, { useCallback, useEffect, useState, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  BrowserRouter,
  Routes,
  Route,
  Link,
  Navigate,
  useNavigate,
  useLocation,
} from "react-router-dom";
import {
  ArrowRight,
  ArrowUpRight,
  Plane,
  Map,
  Coins,
  Camera,
  Plus,
  LogOut,
  MapPin,
  Ticket,
  Bell,
  Check,
} from "lucide-react";
import {
  AppState,
  useApp,
  Brand,
  Field,
  Form,
  Status,
  Empty,
  Button,
  Budget,
  Modal,
  Metric,
} from "./ui";
import { api, useLoad, cash, day, time, image } from "./api";
import { TripForm } from "./TripForm";
import Trip from "./Trip";
import { Forgot, Security } from "./Account";
import "@fontsource-variable/dm-sans";
import "@fontsource/fraunces/latin-500.css";
import "@fontsource/fraunces/latin-500-italic.css";
import "./style.css";

function Landing() {
  return (
    <div className="landing">
      <header>
        <Brand />
        <nav>
          <Link to="/login" className="plain">
            Log in
          </Link>
          <Link className="btn" to="/register">
            Get started <ArrowUpRight size={17} />
          </Link>
        </nav>
      </header>
      <main>
        <section className="hero">
          <div className="pitch">
            <span className="eyebrow">
              <Plane size={17} /> Group travel planner
            </span>
            <h1>
              Good trips
              <br />
              start <em>together.</em>
            </h1>
            <p>
              Plan your days, split expenses, and keep every memory in one
              shared space for your travel crew.
            </p>
            <div className="row">
              <Link className="btn large" to="/register">
                Plan a trip <ArrowRight size={20} />
              </Link>
              <Link className="textlink" to="/join">
                <Ticket size={19} /> Join a trip
              </Link>
            </div>
          </div>
          <div className="poster">
            <img
              src="/coast.png"
              alt="Illustration of sailboats and a sunlit Italian coastal village"
            />
            <div className="signature">
              <span>
                <MapPin size={17} /> Amalfi Coast, Italy
              </span>
              <span>40°38′ N &nbsp; 14°36′ E</span>
            </div>
            <div className="stamp" aria-hidden="true">
              <Plane size={32} /> <b>TRIPLEDGER</b>
            </div>
          </div>
        </section>
        <section className="features">
          {[
            [
              Map,
              "Plan together",
              "Build a day-by-day itinerary that everyone can edit.",
            ],
            [
              Coins,
              "Split fairly",
              "See who paid, what you owe, and how to settle up.",
            ],
            [
              Camera,
              "Relive the trip",
              "Collect shared photos, videos, and a trip report.",
            ],
          ].map(([Icon, title, desc]) => (
            <div key={title}>
              <i>
                <Icon />
              </i>
              <div>
                <h3>{title}</h3>
                <p>{desc}</p>
              </div>
            </div>
          ))}
        </section>
      </main>
    </div>
  );
}

function Login({ create = false }) {
  const { setMe } = useApp(),
    loc = useLocation();
  const next = loc.state?.next || "/home";
  return (
    <main className="auth">
      <section>
        <Brand />
        <div>
          <span className="eyebrow">
            {create ? "Your first step" : "Travel journal"}
          </span>
          <h1>{create ? "Create account" : "Welcome back"}</h1>
          <Form
            title={create ? "Create account" : "Log in"}
            submit={async (data) => {
              setMe(
                await api(
                  create ? "/auth/register" : "/auth/login",
                  "POST",
                  data,
                ),
              );
            }}
          >
            {create && (
              <Field
                label="Name"
                name="name"
                autoComplete="name"
                maxLength={60}
              />
            )}
            <Field
              label="Email"
              name="email"
              type="email"
              autoComplete="email"
            />
            <Field
              label="Password"
              name="password"
              type="password"
              minLength={10}
              maxLength={128}
              autoComplete={create ? "new-password" : "current-password"}
            />
            {create && <small>Use at least 10 characters.</small>}
            {!create && <Link to="/forgot">Forgot password?</Link>}
          </Form>
          <p>
            {create ? "Have an account? " : "New here? "}
            <Link to={create ? "/login" : "/register"} state={{ next }}>
              {create ? "Log in" : "Create account"}
            </Link>
          </p>
        </div>
      </section>
      <aside />
    </main>
  );
}
function Header() {
  const { me } = useApp();
  const [show, set] = useState(false),
    [version, tick] = useState(0);
  const limited = me.verification_required && !me.verified;
  const alerts = useLoad(limited ? null : "/notifications", version);
  useEffect(() => {
    const id = setInterval(() => tick((v) => v + 1), 30000);
    return () => clearInterval(id);
  }, []);
  return (
    <header>
      <Brand />
      <nav>
        {!limited && (
          <>
            <Link className="plain" to="/home">
              My trips
            </Link>
            <button
              className="icon ghost"
              aria-label="Notifications"
              onClick={() => {
                tick((v) => v + 1);
                set(true);
              }}
            >
              <Bell size={20} />
              {alerts.data?.some((a) => !a.seen) && <span className="dot" />}
            </button>
          </>
        )}
        <Link className="avatar" aria-label="Profile" to="/profile">
          {me.name[0]}
        </Link>
        <Button
          className="icon ghost"
          aria-label="Log out"
          run={async () => {
            await api("/auth/logout", "POST");
            window.location.replace("/");
          }}
        >
          <LogOut size={18} />
        </Button>
      </nav>
      {show && (
        <Modal title="Notifications" close={() => set(false)}>
          <div className="stack">
            {alerts.data ? (
              alerts.data.length ? (
                <>
                  <Button
                    run={async () => {
                      await api("/notifications/read", "POST");
                      tick((v) => v + 1);
                    }}
                  >
                    <Check />
                    Mark all read
                  </Button>
                  {alerts.data.map((a) => (
                    <Link
                      onClick={() => set(false)}
                      key={a.id}
                      to={"/trips/" + a.tid}
                    >
                      {!a.seen && "• "}
                      {a.name} {a.action} · {a.trip}
                      <br />
                      <small>{time(a.created)}</small>
                    </Link>
                  ))}
                </>
              ) : (
                <Empty>You're all caught up.</Empty>
              )
            ) : (
              <Status {...alerts} />
            )}
          </div>
        </Modal>
      )}
    </header>
  );
}
function Profile() {
  const { me, setMe, notify } = useApp();
  return (
    <main className="narrow stack">
      <h1>Profile & settings</h1>
      <section className="panel">
        <Form
          title="Update profile"
          submit={async (d) => {
            setMe(await api("/auth/me", "PUT", d));
            notify("Profile updated");
          }}
        >
          <Field
            label="Display name"
            name="name"
            defaultValue={me.name}
            maxLength={60}
          />
          <Field label="Email" type="email" disabled value={me.email} />
        </Form>
      </section>
      <Security />
    </main>
  );
}
function Dashboard() {
  const { me } = useApp();
  const [version, tick] = useState(0),
    [filter, set] = useState("All");
  const [trips, fill] = useState(null),
    [error, fail] = useState();
  useEffect(() => {
    let active = true;
    async function load() {
      let rows = [],
        batch;
      do {
        batch = await api("/trips?offset=" + rows.length);
        rows = rows.concat(batch);
      } while (active && batch.length === 20);
      if (active) {
        fill(rows);
        fail(null);
      }
    }
    load().catch((e) => fail(e.message));
    const timer = setInterval(() => tick((v) => v + 1), 20000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [version]);
  const statuses = ["Upcoming", "Ongoing", "Completed", "Past", "Archived"];
  const filtered = trips?.filter((t) =>
    filter === "All" ? !t.archived : t.status === filter,
  );
  return (
    <main className="stack wide">
      <div className="between">
        <div>
          <span className="eyebrow">Travel dashboard</span>
          <h1>Hi, {me.name.split(" ")[0]}</h1>
        </div>
        <div className="row">
          <Link className="btn secondary" to="/join">
            <Ticket size={18} />
            Join a trip
          </Link>
          <Link className="btn" to="/new">
            <Plus size={18} />
            New trip
          </Link>
        </div>
      </div>
      {trips ? (
        <>
          <div className="grid three">
            {statuses.slice(0, 3).map((status) => (
              <Metric key={status} label={status}>
                {trips.filter((t) => t.status === status).length}
              </Metric>
            ))}
          </div>
          <div className="between">
            <h2>My trips</h2>
            <select
              aria-label="Filter trips"
              value={filter}
              onChange={(e) => set(e.target.value)}
            >
              <option value="All">All active trips</option>
              {statuses.map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
          </div>
          {filtered.length ? (
            <div className="grid cards">
              {filtered.map((t) => {
                const self = t.members.find((m) => m.id === me.id);
                return (
                  <Link key={t.id} className="card" to={"/trips/" + t.id}>
                    <img src={image(t.id, t.cover)} alt="" />
                    <section className="stack">
                      <div className="between">
                        <span className="tag">{t.status}</span>
                        <small>
                          {t.unread > 0 && t.unread + " unread · "}
                          {t.members.filter((m) => m.active).length}{" "}
                          {t.members.filter((m) => m.active).length === 1
                            ? "traveler"
                            : "travelers"}
                        </small>
                      </div>
                      <h2>{t.name}</h2>
                      <small>
                        <MapPin size={14} /> {t.destinations} · {day(t.start)}
                      </small>
                      <Budget t={t} />
                      <div className="between">
                        <small>
                          Your share
                          <br />
                          <b>{cash(self.share, t.currency)}</b>
                        </small>
                        <small>
                          {self.net < 0 ? "You owe" : "You’re owed"}
                          <br />
                          <b>{cash(Math.abs(self.net), t.currency)}</b>
                        </small>
                      </div>
                    </section>
                  </Link>
                );
              })}
            </div>
          ) : (
            <Empty>
              {filter === "All"
                ? "Create a trip or join your group with an invitation code."
                : "No trips match this filter."}
            </Empty>
          )}
        </>
      ) : (
        <Status error={error} />
      )}
    </main>
  );
}
function Join() {
  const go = useNavigate();
  return (
    <main className="narrow">
      <h1>Join a trip</h1>
      <section className="panel">
        <Form
          title="Join group"
          submit={async (data) => {
            const trip = await api("/join", "POST", data);
            go("/trips/" + trip.id);
          }}
        >
          <Field
            label="Private invitation code"
            name="token"
            autoComplete="off"
          />
          <small>
            Ask the trip owner or an administrator for a single-use code.
          </small>
        </Form>
      </section>
    </main>
  );
}
function App() {
  const [me, setMe] = useState(),
    [toast, setToast] = useState(null),
    [problem, setProblem] = useState();
  const timeout = useRef();
  const notify = useCallback((message, bad = false) => {
    setToast({ message, bad });
    clearTimeout(timeout.current);
    timeout.current = setTimeout(() => setToast(null), 4500);
  }, []);
  useEffect(() => {
    function signedout() {
      setMe(null);
    }
    window.addEventListener("signedout", signedout);
    api("/auth/me")
      .then(setMe)
      .catch((e) => setProblem(e.message));
    return () => window.removeEventListener("signedout", signedout);
  }, []);
  const loc = useLocation();
  if (me === undefined)
    return (
      <main>
        <Status error={problem} />
      </main>
    );
  return (
    <AppState.Provider value={{ me, setMe, notify }}>
      {me && <Header />}
      <Routes>
        {!me ? (
          <>
            <Route path="/" element={<Landing />} />
            <Route path="/register" element={<Login create />} />
            <Route path="/login" element={<Login />} />
            <Route path="/forgot" element={<Forgot />} />
            <Route
              path="*"
              element={
                <Navigate replace state={{ next: loc.pathname }} to="/login" />
              }
            />
          </>
        ) : me.verification_required && !me.verified ? (
          <>
            <Route path="/profile" element={<Profile />} />
            <Route path="*" element={<Navigate replace to="/profile" />} />
          </>
        ) : (
          <>
            <Route path="/home" element={<Dashboard />} />
            <Route
              path="/new"
              element={
                <main className="narrow">
                  <h1>New trip</h1>
                  <section className="panel">
                    <TripForm />
                  </section>
                </main>
              }
            />
            <Route path="/profile" element={<Profile />} />
            <Route path="/join" element={<Join />} />
            <Route path="/trips/:tid/:tab?" element={<Trip />} />
            <Route
              path="*"
              element={
                <Navigate
                  replace
                  to={
                    ["/login", "/register"].includes(loc.pathname) &&
                    /^\/(join|profile|new|home|trips\/\d+(\/\w+)?)$/.test(
                      loc.state?.next,
                    )
                      ? loc.state.next
                      : "/home"
                  }
                />
              }
            />
          </>
        )}
      </Routes>
      {toast && (
        <div className={"toast " + (toast.bad ? "bad" : "")} role="status">
          {toast.message}
        </div>
      )}
    </AppState.Provider>
  );
}
createRoot(document.getElementById("root")).render(
  <BrowserRouter>
    <App />
  </BrowserRouter>,
);
