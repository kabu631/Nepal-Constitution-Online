"use client";
import { useSyncExternalStore } from "react";

/** A random id kept in this browser. It links bookmarks and quiz results for a reader who is not signed in;
 * the server uses the account instead once they are. */
export function clientId(): string {
  let id = localStorage.getItem("client-id");
  if (!id) {
    const b = crypto.getRandomValues(new Uint8Array(16));
    b[6] = (b[6] & 15) | 64;
    b[8] = (b[8] & 63) | 128;
    const h = [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
    id = `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
    localStorage.setItem("client-id", id);
  }
  return id;
}

const EVENT = "local-change";
const cache = new Map<string, { raw: string | null; value: unknown }>();

export function useStored<T>(key: string, fallback: T): [T, (v: T) => void] {
  const read = () => {
    const raw = localStorage.getItem(key);
    const c = cache.get(key);
    if (c && c.raw === raw) return c.value as T;
    let value: T = fallback;
    try {
      if (raw) value = JSON.parse(raw);
    } catch {}
    cache.set(key, { raw, value });
    return value;
  };
  const value = useSyncExternalStore(
    (cb) => {
      addEventListener(EVENT, cb);
      addEventListener("storage", cb);
      return () => {
        removeEventListener(EVENT, cb);
        removeEventListener("storage", cb);
      };
    },
    read,
    () => fallback,
  );
  return [value, (v) => { localStorage.setItem(key, JSON.stringify(v)); dispatchEvent(new Event(EVENT)); }];
}
