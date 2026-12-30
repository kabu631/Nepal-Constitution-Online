"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { Field, PasswordField, passwordProblem, Problem, useSend } from "./account-forms";
import { useLang } from "./lang";
import { Button } from "./ui/button";

export type User = { name: string; email: string; since: string };

export function LogoutButton() {
  const { tr } = useLang();
  const { busy, error, send } = useSend();
  return (
    <>
      <Button variant="outline" disabled={busy} onClick={() => send(async () => { await api("/account/logout", { method: "POST" }); location.assign("/"); })}>{tr("logout")}</Button>
      <Problem error={error} />
    </>
  );
}

export function AccountSettings({ user }: { user: User }) {
  return <div className="max-w-md space-y-9"><Name user={user} /><Password email={user.email} /><Delete /></div>;
}

const Done = ({ show }: { show: boolean }) => {
  const { tr } = useLang();
  return <p role="status" className="text-success">{show && tr("saved")}</p>;
};

function Name({ user }: { user: User }) {
  const { tr } = useLang();
  const { busy, error, send } = useSend();
  const [done, setDone] = useState(false);
  return (
    <form className="space-y-3" onSubmit={(e) => {
      e.preventDefault();
      const name = new FormData(e.currentTarget).get("name");
      setDone(false);
      send(async () => { await api("/account/me", { method: "PUT", json: { name } }); setDone(true); });
    }}>
      <Field label={tr("yourName")} name="name" defaultValue={user.name} autoComplete="name" minLength={2} maxLength={80} />
      <p className="break-words text-muted-foreground">{tr("email")}: {user.email}</p>
      <Problem error={error} />
      <Button type="submit" variant="outline" disabled={busy}>{tr("save")}</Button>
      <Done show={done} />
    </form>
  );
}

function Password({ email }: { email: string }) {
  const { tr } = useLang();
  const { busy, error, setError, send } = useSend();
  const [done, setDone] = useState(false);
  return (
    <form className="space-y-3 border-t pt-7" onSubmit={(e) => {
      e.preventDefault();
      const el = e.currentTarget;
      const f = new FormData(el);
      setDone(false);
      const problem = passwordProblem(String(f.get("new")), email);
      if (problem) return setError(problem);
      send(async () => { await api("/account/password", { method: "POST", json: { old: f.get("old"), new: f.get("new") } }); el.reset(); setDone(true); });
    }}>
      <h3 className="text-lg font-semibold">{tr("changePassword")}</h3>
      <PasswordField label={tr("oldPassword")} name="old" autoComplete="current-password" />
      <PasswordField label={tr("newPassword")} hint={tr("passwordHint")} name="new" autoComplete="new-password" />
      <Problem error={error} />
      <Button type="submit" variant="outline" disabled={busy}>{tr("changePassword")}</Button>
      <Done show={done} />
    </form>
  );
}

function Delete() {
  const { tr } = useLang();
  const { busy, error, send } = useSend();
  const [open, setOpen] = useState(false);
  return (
    <section className="space-y-3 border-t pt-7">
      <h3 className="text-lg font-semibold">{tr("deleteAccount")}</h3>
      <p className="text-muted-foreground">{tr("deleteNote")}</p>
      {!open ? <Button variant="outline" onClick={() => setOpen(true)}>{tr("deleteAccount")}</Button> : (
        <form className="space-y-3" onSubmit={(e) => {
          e.preventDefault();
          const password = new FormData(e.currentTarget).get("password");
          send(async () => { await api("/account/delete", { method: "POST", json: { password } }); location.assign("/"); });
        }}>
          <PasswordField label={tr("password")} name="password" autoComplete="current-password" />
          <Problem error={error} />
          <div className="flex gap-3"><Button type="submit" disabled={busy}>{tr("deleteForever")}</Button><Button variant="outline" onClick={() => setOpen(false)}>{tr("cancel")}</Button></div>
        </form>
      )}
    </section>
  );
}
