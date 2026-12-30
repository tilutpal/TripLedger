import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { CheckCircle, KeyRound, Mail, ShieldCheck } from "lucide-react";
import { api } from "./api";
import { Brand, Button, Field, Form, Modal, useApp } from "./ui";

function Code({ label }) {
  return (
    <Field
      label={label}
      name="code"
      autoComplete="one-time-code"
      spellCheck="false"
      minLength={20}
      maxLength={100}
    />
  );
}
function NewPassword() {
  return (
    <>
      <Field
        label="New password"
        name="new_password"
        type="password"
        autoComplete="new-password"
        minLength={10}
        maxLength={128}
      />
      <Field
        label="Confirm new password"
        name="confirm"
        type="password"
        autoComplete="new-password"
        minLength={10}
        maxLength={128}
      />
      <small>Use at least 10 characters.</small>
    </>
  );
}
function LocalHint() {
  return (
    <small>
      Local preview · Open the newest matching .eml file in the project's
      .local/mail folder with a text editor. No email leaves this computer.
    </small>
  );
}
export function Forgot() {
  const [requested, set] = useState(null);
  const { notify } = useApp(),
    go = useNavigate();
  return (
    <main className="auth">
      <section>
        <Brand />
        <div className="stack">
          <span className="eyebrow">
            <KeyRound size={17} />
            Account recovery
          </span>
          <h1>Reset password</h1>
          {!requested ? (
            <Form
              title="Request reset code"
              submit={async (d) => set(await api("/auth/forgot", "POST", d))}
            >
              <Field
                label="Email"
                name="email"
                type="email"
                autoComplete="email"
              />
            </Form>
          ) : (
            <>
              <p role="status">
                If this account exists, we’ll send a private code. It expires in
                20 minutes.
              </p>
              {requested.local_mail && <LocalHint />}
              <Form
                title="Reset password"
                submit={async ({ code, new_password, confirm }) => {
                  if (new_password !== confirm)
                    throw Error("Passwords must match");
                  await api("/auth/reset", "POST", { code, new_password });
                  notify("Password reset. Sign in with your new password.");
                  go("/login", { replace: true });
                }}
              >
                <Code label="Reset code" />
                <NewPassword />
              </Form>
              <button className="ghost" onClick={() => set(null)}>
                Request another code
              </button>
            </>
          )}
          <Link to="/login">Back to login</Link>
        </div>
      </section>
      <aside />
    </main>
  );
}

function Current() {
  return (
    <Field
      label="Current password"
      name="current_password"
      type="password"
      autoComplete="current-password"
      maxLength={128}
    />
  );
}
export function Security() {
  const { me, setMe, notify } = useApp();
  const [closing, show] = useState(false),
    [sent, set] = useState(me.verification_required);
  return (
    <>
      <section className="panel stack">
        <div className="between">
          <h2>Email verification</h2>
          {me.verified ? (
            <span className="tag">
              <CheckCircle size={16} />
              Verified
            </span>
          ) : (
            <Mail />
          )}
        </div>
        {me.verified ? (
          <p>Your email address is verified.</p>
        ) : (
          <>
            <p>
              {me.verification_required
                ? "Confirm your address before opening trips."
                : "Verify your address to accept email invitations."}{" "}
              Codes expire after 20 minutes.
            </p>
            <Button
              run={async () => {
                await api("/auth/verification", "POST");
                set(true);
              }}
              done="Verification code requested"
            >
              {sent ? "Resend verification code" : "Send verification code"}
            </Button>
            {sent && (
              <>
                {me.local_mail && <LocalHint />}
                <Form
                  title="Verify email"
                  submit={async (d) => {
                    setMe(await api("/auth/verify", "POST", d));
                    notify("Email verified");
                  }}
                >
                  <Code label="Verification code" />
                </Form>
              </>
            )}
          </>
        )}
      </section>
      <section className="panel stack">
        <div className="between">
          <h2>Change password</h2>
          <ShieldCheck />
        </div>
        <p>Changing your password signs you out on other devices.</p>
        <Form
          title="Save password"
          submit={async ({ current_password, new_password, confirm }, form) => {
            if (new_password !== confirm) throw Error("Passwords must match");
            await api("/auth/password", "POST", {
              current_password,
              new_password,
            });
            form.reset();
            notify("Password changed");
          }}
        >
          <Current />
          <NewPassword />
        </Form>
      </section>
      <section className="panel stack">
        <h2>Close account</h2>
        <p>
          Closing your account permanently removes access. Transfer any shared
          trips you own first.
        </p>
        <button className="secondary" onClick={() => show(true)}>
          Close my account
        </button>
      </section>
      {closing && (
        <Modal title="Permanently close account?" close={() => show(false)}>
          <Form
            title="Confirm account closure"
            submit={async (d) => {
              await api("/auth/close", "POST", d);
              window.location.replace("/");
            }}
          >
            <p>
              Your profile is anonymized. Your messages, gallery uploads and
              covers are removed. Shared trip plans, receipts, ledger entries
              and their history remain. You cannot undo this.
            </p>
            <Current />
            <label className="row">
              <input type="checkbox" required />I understand the effects of
              closing my account.
            </label>
          </Form>
        </Modal>
      )}
    </>
  );
}
