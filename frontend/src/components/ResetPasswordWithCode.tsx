import { useEffect, useState } from "react";
import { friendlyCodeError } from "../lib/authErrors";

const RESEND_COOLDOWN_S = 60;
const MIN_PASSWORD_LENGTH = 6;

type Step = "email" | "code" | "password";

export type ResetPasswordWithCodeProps = {
  initialEmail?: string;
  /** Emails a reset code. Resolves to an error message, or null. */
  sendCode: (email: string) => Promise<string | null>;
  /** Checks the code (this signs the person in). Resolves to an error message, or null. */
  verifyCode: (email: string, code: string) => Promise<string | null>;
  /** Saves the new password for the signed-in person. Resolves to an error message, or null. */
  setNewPassword: (password: string) => Promise<string | null>;
  onCancel: () => void;
};

export default function ResetPasswordWithCode({
  initialEmail = "",
  sendCode,
  verifyCode,
  setNewPassword,
  onCancel,
}: ResetPasswordWithCodeProps) {
  const [step, setStep] = useState<Step>("email");
  const [email, setEmail] = useState(initialEmail);
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [cooldown, setCooldown] = useState(0);

  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = window.setTimeout(() => setCooldown((s) => s - 1), 1000);
    return () => window.clearTimeout(timer);
  }, [cooldown]);

  const digits = code.replace(/\D/g, "");

  async function run(action: () => Promise<string | null>, onSuccess: () => void) {
    setBusy(true);
    setError("");
    setNotice("");
    const message = await action();
    setBusy(false);
    if (message) setError(friendlyCodeError(message));
    else onSuccess();
  }

  function handleSend(e?: React.FormEvent) {
    e?.preventDefault();
    const address = email.trim();
    if (!address) return;
    void run(
      () => sendCode(address),
      () => {
        setEmail(address);
        setStep("code");
        setCode("");
        setCooldown(RESEND_COOLDOWN_S);
        // Same wording whether or not the account exists, so the form can't be used to look up accounts.
        setNotice(`If an account exists for ${address}, a code is on its way.`);
      }
    );
  }

  function handleVerify(e: React.FormEvent) {
    e.preventDefault();
    if (digits.length < 6) return;
    void run(
      () => verifyCode(email, digits),
      () => setStep("password")
    );
  }

  function handleSave(e: React.FormEvent) {
    e.preventDefault();
    if (password.length < MIN_PASSWORD_LENGTH) {
      setError(`Use at least ${MIN_PASSWORD_LENGTH} characters.`);
      return;
    }
    if (password !== confirm) {
      setError("The two passwords don't match.");
      return;
    }
    // On success the parent opens the journal; nothing more to show here.
    void run(
      () => setNewPassword(password),
      () => undefined
    );
  }

  return (
    <div className="verify-code">
      {step === "email" && (
        <>
          <p className="verify-intro">Enter your email and we'll send you a code to reset your password.</p>
          <form className="auth-form" onSubmit={handleSend}>
            <label>
              Email
              <input
                type="email"
                placeholder="you@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                autoFocus
                required
              />
            </label>
            <button className="primary-button auth-button" type="submit" disabled={busy}>
              {busy ? "Sending..." : "Send code"}
            </button>
          </form>
        </>
      )}

      {step === "code" && (
        <>
          <form className="auth-form" onSubmit={handleVerify}>
            <label>
              Code from your email
              <input
                className="verify-input"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                placeholder="123456"
                maxLength={12}
                value={code}
                onChange={(e) => setCode(e.target.value.replace(/[^\d\s]/g, ""))}
                autoFocus
                required
              />
            </label>
            <button className="primary-button auth-button" type="submit" disabled={busy || digits.length < 6}>
              {busy ? "Checking..." : "Continue"}
            </button>
          </form>
          <div className="verify-actions">
            <button type="button" className="switch-button" onClick={() => handleSend()} disabled={cooldown > 0 || busy}>
              {cooldown > 0 ? `Send a new code in ${cooldown}s` : "Send a new code"}
            </button>
          </div>
        </>
      )}

      {step === "password" && (
        <>
          <p className="verify-intro">Code accepted. Choose a new password for {email}.</p>
          <form className="auth-form" onSubmit={handleSave}>
            <label>
              New password
              <input
                type="password"
                autoComplete="new-password"
                placeholder={`At least ${MIN_PASSWORD_LENGTH} characters`}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoFocus
                required
              />
            </label>
            <label>
              Confirm new password
              <input
                type="password"
                autoComplete="new-password"
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
                required
              />
            </label>
            <button className="primary-button auth-button" type="submit" disabled={busy}>
              {busy ? "Saving..." : "Save password and continue"}
            </button>
          </form>
        </>
      )}

      {error && (
        <p className="auth-message verify-error" role="alert">
          {error}
        </p>
      )}
      {notice && !error && (
        <p className="auth-message" role="status">
          {notice}
        </p>
      )}

      {step !== "password" && (
        <div className="verify-actions">
          <button type="button" className="switch-button" onClick={onCancel}>
            Back to log in
          </button>
        </div>
      )}
      {step === "code" && <p className="verify-hint">Can't find it? Check spam. Codes expire after an hour.</p>}
    </div>
  );
}
