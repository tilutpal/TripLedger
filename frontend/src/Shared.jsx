import React, { useState, useEffect, useRef } from "react";
import { Download, Trash2, Upload } from "lucide-react";
import {
  useApp,
  Modal,
  Pager,
  Form,
  Field,
  Empty,
  Status,
  Button,
  Metric,
  Charts,
} from "./ui";
import { cash, useLoad, time, day, name, upload, image, api } from "./api";
import { Suggestions } from "./Ledger";

export function Chat({ t, path, change, admin, version, write, refresh }) {
  const { me } = useApp();
  const [pages, set] = useState(1),
    [messages, fill] = useState(),
    [problem, fail] = useState();
  const last = useRef(0),
    bottom = useRef();
  useEffect(() => {
    let stop = false;
    async function load() {
      let all = [],
        before = "";
      for (let i = 0; i < pages; i++) {
        const rows = await api(path + "/messages" + before);
        all = rows.concat(all);
        if (rows.length < 40) break;
        before = "?before=" + rows[0].id;
      }
      if (stop) return;
      fill(all);
      fail(null);
      const id = all.at(-1)?.id;
      if (id && id !== last.current) {
        last.current = id;
        requestAnimationFrame(() => {
          if (bottom.current)
            bottom.current.scrollTop = bottom.current.scrollHeight;
        });
        if (all.at(-1).user_id !== me.id || t.unread) {
          await api(path + "/messages/" + id + "/read", "POST");
          refresh();
        }
      }
    }
    load().catch((e) => {
      if (!stop) fail(e.message);
    });
    return () => {
      stop = true;
    };
  }, [path, version, pages]);
  return (
    <section className="panel stack">
      <h2>Group chat</h2>
      {problem && <Status error={problem} />}
      <div className="thread stack" ref={bottom} role="log">
        {messages ? (
          messages.length ? (
            <>
              {messages.length === pages * 40 && (
                <button className="ghost" onClick={() => set(pages + 1)}>
                  Older messages
                </button>
              )}
              {messages.map((m) => (
                <div
                  key={m.id}
                  className={"bubble " + (m.user_id === me.id ? "mine" : "")}
                >
                  <div className="between">
                    <small>
                      <b>{name(t, m.user_id)}</b> · {time(m.created)}
                    </small>
                    {write && (admin || me.id === m.user_id) && (
                      <Button
                        className="ghost icon"
                        aria-label="Delete message"
                        ask="Delete this message?"
                        run={() => change("/messages/" + m.id, "DELETE")}
                      >
                        <Trash2 size={15} />
                      </Button>
                    )}
                  </div>
                  <div>{m.body}</div>
                </div>
              ))}
            </>
          ) : (
            <Empty>Start the conversation with your group.</Empty>
          )
        ) : (
          !problem && <Status />
        )}
      </div>
      {write && (
        <Form
          className="composer"
          title="Send"
          submit={async (d, form) => {
            await change("/messages", "POST", d);
            form.reset();
          }}
        >
          <input
            aria-label="Message"
            required
            name="body"
            maxLength={2000}
            placeholder="Write a message…"
            autoComplete="off"
          />
        </Form>
      )}
    </section>
  );
}

function MediaTile({ t, m, remove }) {
  const src = image(t.id, m.id);
  return (
    <article className="card">
      {m.mime.startsWith("video") ? (
        <video preload="metadata" src={src} controls playsInline />
      ) : (
        <a href={src} target="_blank" rel="noreferrer">
          <img
            loading="lazy"
            src={src + "?thumb=true"}
            alt={m.caption || "Shared photo"}
          />
        </a>
      )}
      <section className="stack">
        {m.caption && <b>{m.caption}</b>}
        <div className="between">
          <small>
            {name(t, m.user_id)} · {time(m.created)}
          </small>
          <div className="row">
            <a aria-label="Download media" href={src + "?download=true"}>
              <Download size={18} />
            </a>
            {remove && (
              <Button
                className="icon ghost"
                aria-label="Delete media"
                ask="Permanently remove this upload?"
                run={remove}
              >
                <Trash2 size={17} />
              </Button>
            )}
          </div>
        </div>
      </section>
    </article>
  );
}
export function Gallery({ t, path, version, admin, write, change, refresh }) {
  const [offset, set] = useState(0),
    [open, show] = useState(false);
  const { me } = useApp();
  const { data, error } = useLoad(path + "/media?offset=" + offset, version);
  return (
    <>
      <div className="between">
        <h2>Gallery</h2>
        {write && (
          <button onClick={() => show(true)}>
            <Upload />
            Upload memory
          </button>
        )}
      </div>
      {data ? (
        <>
          {!data.length && <Empty>No memories on this page.</Empty>}
          {Object.entries(
            Object.groupBy(data, (m) => m.created.slice(0, 10)),
          ).map(([d, items]) => (
            <section className="stack" key={d}>
              <h3>{day(d)}</h3>
              <div className="grid cards">
                {items.map((m) => (
                  <MediaTile
                    t={t}
                    m={m}
                    key={m.id}
                    remove={
                      write && (admin || me.id === m.user_id)
                        ? () => change("/media/" + m.id, "DELETE")
                        : null
                    }
                  />
                ))}
              </div>
            </section>
          ))}
          <Pager offset={offset} set={set} length={data.length} size={24} />
        </>
      ) : (
        <Status error={error} />
      )}
      {open && (
        <Modal title="Upload memory" close={() => show(false)}>
          <Form
            title="Share with group"
            submit={async (d) => {
              await upload(path, d.file, "gallery", d.caption);
              show(false);
              set(0);
              refresh();
            }}
          >
            <Field
              label="Photo or video"
              name="file"
              type="file"
              accept="image/jpeg,image/png,image/webp,video/mp4,video/webm"
            />
            <small>
              JPG, PNG or WebP up to 8 MiB. MP4 or WebM up to 40 MiB.
            </small>
            <Field
              label="Caption"
              required={false}
              name="caption"
              maxLength={240}
            />
          </Form>
        </Modal>
      )}
    </>
  );
}

export function Summary({ t, path, version, write, admin, change }) {
  const { data: r, error } = useLoad(
    t.completed ? path + "/summary" : null,
    version,
  );
  if (!t.completed)
    return (
      <section className="panel stack">
        <h2>Trip report</h2>
        <p>
          The report will appear when an administrator or owner completes the
          trip.
        </p>
        {admin && write && (
          <Button
            run={() => change("/state/complete")}
            ask="Mark this trip complete and generate the report?"
          >
            Complete trip
          </Button>
        )}
      </section>
    );
  if (!r) return <Status error={error} />;
  return (
    <>
      <div className="between">
        <div>
          <h2>
            {r.name} · {r.duration} {r.duration === 1 ? "day" : "days"}
          </h2>
          <small>Updated {time(r.generated)}</small>
        </div>
        <a className="btn" href={"/api" + path + "/report.pdf"} download>
          <Download />
          Download PDF
        </a>
      </div>
      <div className="grid three">
        {[
          ["Total spent", r.total],
          ["Budget", r.budget],
          ["Average per traveler", r.average],
        ].map(([k, v]) => (
          <Metric key={k} label={k}>
            {cash(v, r.currency)}
          </Metric>
        ))}
      </div>
      <section className="panel stack">
        <h3>Trip highlights</h3>
        <p>Destinations · {r.destinations}</p>
        <p>
          Recorded visits · {r.visited.join(", ") || "None marked complete"}
        </p>
        {r.activities.map((a, i) => (
          <div key={i}>
            {day(a.date)} · {a.title}
          </div>
        ))}
        <small>
          {r.photos} {r.photos === 1 ? "photo" : "photos"} · {r.videos}{" "}
          {r.videos === 1 ? "video" : "videos"}
        </small>
        <div className="grid cards">
          {r.memories.map((m) => (
            <a
              key={m.id}
              href={image(t.id, m.id)}
              target="_blank"
              rel="noreferrer"
            >
              <img
                className="preview"
                src={image(t.id, m.id) + "?thumb=true"}
                alt={m.caption || "Memory"}
              />
              {m.caption}
            </a>
          ))}
        </div>
      </section>
      <Charts t={r} />
      <Suggestions t={r} />
    </>
  );
}
