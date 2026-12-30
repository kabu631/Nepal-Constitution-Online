"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { clientId } from "@/lib/client-id";
import { num } from "@/lib/format";
import { hasKey, type Key } from "@/lib/i18n";
import { useLang } from "./lang";
import { Button } from "./ui/button";
import { Input } from "./ui/input";

export type AccountConfig = { email: "live" | "test" | "off"; code_minutes: number; resend_seconds: number };

/** The API answers with a short code such as "code_wrong"; the wording is chosen here, in the reader's language. */
export function errorKey(e: unknown): Key {
  if (!(e instanceof ApiError)) return "errorBody";
  const key = `err_${e.message}`;
  if (hasKey(key)) return key;
  return e.status === 429 ? "tooMany" : e.status === 422 ? "err_details" : "errorBody";
}

/** The same rules as the server, so that a poor password is refused before a message is sent. */
export function passwordProblem(password: string, email: string): Key | null {
  if (password.length < 8) return "err_short_password";
  const [p, e] = [password.toLowerCase(), email.trim().toLowerCase()];
  return new Set(password).size < 4 || (e !== "" && (p.includes(e) || p === e.split("@")[0])) ? "err_weak_password" : null;
}

export function Field({ label, hint, ...p }: { label: string; hint?: string } & React.ComponentProps<"input">) {
  return (
    <div>
      <label htmlFor={p.name} className="mb-1.5 block font-medium">{label}</label>
      <Input id={p.name} required aria-describedby={hint ? `${p.name}-hint` : undefined} {...p} />
      {hint && <p id={`${p.name}-hint`} className="mt-1 text-sm text-muted-foreground">{hint}</p>}
    </div>
  );
}

export function PasswordField(p: { label: string; hint?: string } & React.ComponentProps<"input">) {
  const { tr } = useLang();
  const [show, setShow] = useState(false);
  return (
    <div>
      <Field {...p} type={show ? "text" : "password"} maxLength={128} />
      <label className="mt-1 inline-flex min-h-9 items-center gap-2 text-sm"><input type="checkbox" className="size-4" checked={show} onChange={(e) => setShow(e.target.checked)} />{tr("showPassword")}</label>
    </div>
  );
}

/** Runs one request at a time and keeps the message to show when it fails. */
export function useSend() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Key | null>(null);
  const send = async (work: () => Promise<void>) => {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (e) {
      setError(errorKey(e));
    }
    setBusy(false);
  };
  return { busy, error, setError, send };
}

export const Problem = ({ error }: { error: Key | null }) => {
  const { tr } = useLang();
  return <div role="alert">{error && <p className="border-l-4 border-mark bg-muted px-3 py-2">{tr(error)}</p>}</div>;
};

// a full load, so that every part of the page is drawn for the signed-in reader
const enter = () => location.assign("/account");
const form = "max-w-md space-y-5";

export function LoginForm() {
  const { tr } = useLang();
  const { busy, error, send } = useSend();
  return (
    <form className={form} onSubmit={(e) => {
      e.preventDefault();
      const f = new FormData(e.currentTarget);
      send(async () => { await api("/account/login", { method: "POST", json: { email: f.get("email"), password: f.get("password"), client_id: clientId() } }); enter(); });
    }}>
      <Field label={tr("email")} name="email" type="email" autoComplete="username" maxLength={254} />
      <PasswordField label={tr("password")} name="password" autoComplete="current-password" />
      <Problem error={error} />
      <Button type="submit" disabled={busy} className="w-full">{tr("login")}</Button>
      <p className="flex flex-wrap justify-between gap-x-6"><Link className="link inline-flex min-h-11 items-center" href="/forgot-password">{tr("forgot")}</Link><Link className="link inline-flex min-h-11 items-center" href="/register">{tr("register")}</Link></p>
    </form>
  );
}

/** Counts down the seconds until another code may be asked for. */
function useWait(): [number, (n: number) => void] {
  const [wait, setWait] = useState(0);
  useEffect(() => {
    if (!wait) return;
    const id = setTimeout(() => setWait(wait - 1), 1000);
    return () => clearTimeout(id);
  }, [wait]);
  return [wait, setWait];
}

const link = "link min-h-11 disabled:text-muted-foreground disabled:no-underline";

/** The screen where the code from the email is entered. */
function CodeStep({ email, sent, back, submit, config, wait, busy, error, onCode, onResend, onBack }: {
  email: string; sent: Key; back: Key; submit: Key; config: AccountConfig; wait: number; busy: boolean; error: Key | null; onCode: (code: string) => void; onResend: () => void; onBack: () => void;
}) {
  const { lang, tr } = useLang();
  const box = useRef<HTMLInputElement>(null);
  useEffect(() => box.current?.focus(), []);
  return (
    <form className={form} onSubmit={(e) => { e.preventDefault(); onCode(box.current!.value.trim()); }}>
      <p>{tr(sent)} <strong className="break-all">{email}</strong></p>
      {config.email === "test" && <p className="border-l-4 border-mark bg-notice px-3 py-2 text-sm text-notice-foreground">{tr("testCode")}</p>}
      <div>
        <label htmlFor="code" className="mb-1.5 block font-medium">{tr("code")}</label>
        <Input ref={box} id="code" name="code" required inputMode="numeric" autoComplete="one-time-code" pattern="\s*[0-9०-९]{6}\s*" maxLength={8} className="h-14 text-center font-mono text-2xl tracking-[0.3em]" />
        <p className="mt-1 text-sm text-muted-foreground">{tr("codeLasts").replace("{n}", num(config.code_minutes, lang))}</p>
      </div>
      <Problem error={error} />
      <Button type="submit" disabled={busy} className="w-full">{tr(submit)}</Button>
      <p className="flex flex-wrap justify-between gap-x-6">
        <button type="button" className={link} disabled={wait > 0 || busy} onClick={onResend}>{tr("resend")}{wait > 0 && ` (${num(wait, lang)})`}</button>
        <button type="button" className={link} onClick={onBack}>{tr(back)}</button>
      </p>
    </form>
  );
}

/** The details first, then the code sent by email. */
export function RegisterForm({ config }: { config: AccountConfig }) {
  const { tr } = useLang();
  const { busy, error, setError, send } = useSend();
  const [values, setValues] = useState({ name: "", email: "", password: "" });
  const [step, setStep] = useState<1 | 2>(1);
  const [sentTo, setSentTo] = useState("");
  const [wait, setWait] = useWait();
  const set = (e: React.ChangeEvent<HTMLInputElement>) => setValues({ ...values, [e.target.name]: e.target.value });
  const ask = async () => {
    await api("/account/code", { method: "POST", json: { email: values.email, purpose: "register" } });
    setSentTo(values.email);
    setWait(config.resend_seconds);
  };

  if (config.email === "off") return <p>{tr("accountsOff")}</p>;
  if (step === 2) return (
    <CodeStep email={sentTo} sent="codeSent" back="changeDetails" submit="register" {...{ config, wait, busy, error }} onResend={() => send(ask)} onBack={() => { setError(null); setStep(1); }}
      onCode={(code) => send(async () => {
        try {
          await api("/account/register", { method: "POST", json: { ...values, code, client_id: clientId() } });
        } catch (x) {
          // these are put right on the first step; the code stays good
          if (x instanceof ApiError && ["weak_password", "short_password", "request failed"].includes(x.message)) setStep(1);
          throw x;
        }
        enter();
      })} />
  );
  return (
    <form className={form} onSubmit={(e) => {
      e.preventDefault();
      const problem = passwordProblem(values.password, values.email);
      if (problem) return setError(problem);
      send(async () => { if (sentTo !== values.email || !wait) await ask(); setStep(2); });
    }}>
      <Field label={tr("yourName")} name="name" autoComplete="name" minLength={2} maxLength={80} value={values.name} onChange={set} />
      <Field label={tr("email")} name="email" type="email" autoComplete="username" maxLength={254} value={values.email} onChange={set} />
      <PasswordField label={tr("password")} hint={tr("passwordHint")} name="password" autoComplete="new-password" value={values.password} onChange={set} />
      <Problem error={error} />
      <Button type="submit" disabled={busy} className="w-full">{tr("sendCode")}</Button>
      <p className="text-sm text-muted-foreground">{tr("registerPrivacy")} <Link href="/about#privacy" className="link">{tr("privacy")}</Link></p>
      <p><Link className="link inline-flex min-h-11 items-center" href="/login">{tr("haveAccount")}</Link></p>
    </form>
  );
}

/** A forgotten password, one thing at a time: the address, the code, then the new password twice. */
export function ResetForm({ config }: { config: AccountConfig }) {
  const { lang, tr } = useLang();
  const { busy, error, setError, send } = useSend();
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [email, setEmail] = useState("");
  const [sentTo, setSentTo] = useState("");
  const [code, setCode] = useState("");
  const [show, setShow] = useState(false);
  const [wait, setWait] = useWait();
  const first = useRef<HTMLInputElement>(null);
  useEffect(() => { if (step === 3) first.current?.focus(); }, [step]);
  const ask = async () => {
    await api("/account/code", { method: "POST", json: { email, purpose: "reset" } });
    setSentTo(email);
    setWait(config.resend_seconds);
  };

  if (config.email === "off") return <p>{tr("accountsOff")}</p>;
  return (
    <>
      <p className="mb-5 text-sm text-muted-foreground" aria-live="polite">{tr("stepOf").replace("{n}", num(step, lang)).replace("{of}", num(3, lang))}</p>
      {step === 1 && (
        <form className={form} onSubmit={(e) => { e.preventDefault(); send(async () => { if (sentTo !== email || !wait) await ask(); setStep(2); }); }}>
          <Field label={tr("email")} name="email" type="email" autoComplete="username" maxLength={254} value={email} onChange={(e) => setEmail(e.target.value)} />
          <Problem error={error} />
          <Button type="submit" disabled={busy} className="w-full">{tr("sendCode")}</Button>
          <p><Link className="link inline-flex min-h-11 items-center" href="/login">{tr("backToLogin")}</Link></p>
        </form>
      )}
      {step === 2 && (
        <CodeStep email={sentTo} sent="codeSentIfKnown" back="changeEmail" submit="confirmCode" {...{ config, wait, busy, error }} onResend={() => send(ask)} onBack={() => { setError(null); setStep(1); }}
          onCode={(c) => send(async () => { await api("/account/check-code", { method: "POST", json: { email: sentTo, code: c } }); setCode(c); setStep(3); })} />
      )}
      {step === 3 && (
        <form className={form} onSubmit={(e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          const password = String(f.get("password"));
          const problem = passwordProblem(password, sentTo) ?? (password === f.get("repeat") ? null : "err_mismatch");
          if (problem) return setError(problem);
          send(async () => {
            try {
              await api("/account/reset", { method: "POST", json: { email: sentTo, code, password } });
            } catch (x) {
              if (x instanceof ApiError && x.message === "code_expired") setStep(2); // a new code is asked for there
              throw x;
            }
            enter();
          });
        }}>
          <input type="hidden" name="username" autoComplete="username" value={sentTo} />
          <Field ref={first} label={tr("newPassword")} hint={tr("passwordHint")} name="password" type={show ? "text" : "password"} maxLength={128} autoComplete="new-password" />
          <Field label={tr("repeatPassword")} name="repeat" type={show ? "text" : "password"} maxLength={128} autoComplete="new-password" />
          <label className="inline-flex min-h-9 items-center gap-2 text-sm"><input type="checkbox" className="size-4" checked={show} onChange={(e) => setShow(e.target.checked)} />{tr("showPassword")}</label>
          <Problem error={error} />
          <Button type="submit" disabled={busy} className="w-full">{tr("setPassword")}</Button>
        </form>
      )}
    </>
  );
}
