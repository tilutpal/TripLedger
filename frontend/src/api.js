import { useEffect, useState } from "react";
let refreshing;
export async function api(path, method = "GET", body, retry = true) {
  const form = body instanceof FormData;
  const r = await fetch("/api" + path, {
    method,
    body: form ? body : JSON.stringify(body),
    headers: !form && body ? { "Content-Type": "application/json" } : {},
  });
  if (
    r.status === 401 &&
    retry &&
    ![
      "/auth/login",
      "/auth/register",
      "/auth/logout",
      "/auth/refresh",
    ].includes(path)
  ) {
    if (!refreshing)
      refreshing = api("/auth/refresh", "POST", undefined, false).finally(
        () => {
          refreshing = null;
        },
      );
    try {
      await refreshing;
    } catch (e) {
      window.dispatchEvent(new Event("signedout"));
      throw e;
    }
    return api(path, method, body, false);
  }
  const data = await r
    .json()
    .catch(() => ({ detail: "Cannot reach the server" }));
  if (!r.ok) throw Error(data.detail || "Something went wrong");
  return data;
}
export function useLoad(path, version = 0) {
  const [state, set] = useState({});
  useEffect(() => {
    if (!path) return;
    let cancel = false;
    api(path)
      .then((data) => {
        if (!cancel) set({ path, data });
      })
      .catch((e) => {
        if (!cancel) set({ path, error: e.message });
      });
    return () => {
      cancel = true;
    };
  }, [path, version]);
  return state.path === path ? state : {};
}
export function useLive(tid, refresh) {
  const [live, set] = useState(false);
  useEffect(() => {
    let done = false,
      socket,
      timer,
      tries = 0;
    function open() {
      if (done) return;
      socket = new WebSocket(
        (location.protocol === "https:" ? "wss://" : "ws://") +
          location.host +
          "/api/trips/" +
          tid +
          "/events",
      );
      socket.onopen = () => {
        set(true);
        tries = 0;
      };
      socket.onmessage = (e) => {
        if (JSON.parse(e.data).event === "refresh") refresh();
      };
      socket.onclose = (event) => {
        set(false);
        if (!done && event.code === 4403) {
          clearInterval(poll);
          refresh();
          return;
        }
        if (!done)
          timer = setTimeout(
            () =>
              api("/auth/me")
                .then(open)
                .catch(() => {
                  if (!done) timer = setTimeout(open, 6000);
                }),
            Math.min(15000, 1000 * 2 ** tries++),
          );
      };
    }
    open();
    const poll = setInterval(() => {
      if (socket.readyState !== 1) refresh();
    }, 8000);
    return () => {
      done = true;
      clearInterval(poll);
      clearTimeout(timer);
      socket?.close();
    };
  }, [tid, refresh]);
  return live;
}
export const currencies =
  "INR USD EUR GBP AUD CAD JPY KWD CHF NZD SGD AED THB".split(" ");
export const precision = (c) => ({ JPY: 0, KWD: 3 })[c] ?? 2;
export function minor(raw, c) {
  const p = precision(c);
  const [whole, part = ""] = String(raw).split(".");
  if (!/^\d+(\.\d+)?$/.test(raw) || part.length > p)
    throw Error("Use up to " + p + " decimal places");
  const amount = BigInt(whole + part.padEnd(p, "0"));
  if (amount > 1000000000000n) throw Error("Amount is too large");
  return Number(amount);
}
export function decimal(n, c) {
  const p = precision(c);
  const s = String(Math.abs(n)).padStart(p + 1, "0");
  return (n < 0 ? "-" : "") + (p ? s.slice(0, -p) + "." + s.slice(-p) : s);
}
export function cash(n, c) {
  const [w, d] = decimal(n, c).split(".");
  return c + " " + w.replace(/\B(?=(\d{3})+(?!\d))/g, ",") + (d ? "." + d : "");
}
export const day = (d) =>
  new Date(d + "T00:00:00").toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
export const time = (d) =>
  new Date(d + "Z").toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
export const today = () => new Date().toLocaleDateString("sv-SE");
export const name = (t, id) => t.members.find((m) => m.id === id)?.name;
export const image = (tid, id) =>
  id ? "/api/trips/" + tid + "/media/" + id : "/coast.png";
export async function upload(
  path,
  file,
  purpose = "gallery",
  caption = "",
  expense_id = null,
) {
  const form = new FormData();
  form.set("file", file);
  form.set("purpose", purpose);
  form.set("caption", caption);
  if (expense_id) form.set("expense_id", expense_id);
  return api(path + "/media", "POST", form);
}
