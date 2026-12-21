import { useEffect, useState } from "react";
import { friendlyCodeError } from "../lib/authErrors";

// Supabase lets a new code be requested once every 60 seconds.
const RESEND_COOLDOWN_S = 60;

export type VerifyEmailCodeProps = {
  email: string;
  /** Checks the code with Supabase; resolves to an error message, or null on success. */
  verify: (email: string, code: string) => Promise<string | null>;
  /** Sends a new code; resolves to an error message, or null on success. */
  resend: (email: string) => Promise<string | null>;
  onUseDifferentEmail: () => void;
  /** Start the resend cooldown immediately (a code was just sent). */
  justSent?: boolean;
};

export default function VerifyEmailCode({
  email,
  verify,
  resend,
  onUseDifferentEmail,
  justSent = true,
}: VerifyEmailCodeProps) {
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [cooldown, setCooldown] = useState(justSent ? RESEND_COOLDOWN_S : 0);

  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = window.setTimeout(() => setCooldown((s) => s - 1), 1000);
    return () => window.clearTimeout(timer);
  }, [cooldown]);

  const digits = code.replace(/\D/g, "");
  const canSubmit = digits.length >= 6 && !busy;

  async function handleVerify(e: React.FormEvent) {
    e.preventDefault();
    if (!canSubmit) return;
    setBusy(true);
    setError("");
    setNotice("");
    const message = await verify(email, digits);
    // On success Supabase signs the person in and the app moves on by itself.
    if (message) {
      setError(friendlyCodeError(message));
      setBusy(false);
    }
  }

  async function handleResend() {
    setError("");
    setNotice("");
    const message = await resend(email);
    if (message) {
      setError(friendlyCodeError(message));
    } else {
      setNotice("A new code is on its way.");
      setCode("");
      setCooldown(RESEND_COOLDOWN_S);
    }
  }

  return (
    <div className="verify-code">
      <p className="verify-intro">
        We sent a code to <strong>{email}</strong>. Enter it below to finish creating your account.
      </p>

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
        <button className="primary-button auth-button" type="submit" disabled={!canSubmit}>
          {busy ? "Checking..." : "Verify and continue"}
        </button>
      </form>

      {error && (
        <p className="auth-message verify-error" role="alert">
          {error}
        </p>
      )}
      {notice && (
        <p className="auth-message" role="status">
          {notice}
        </p>
      )}

      <div className="verify-actions">
        <button type="button" className="switch-button" onClick={handleResend} disabled={cooldown > 0}>
          {cooldown > 0 ? `Send a new code in ${cooldown}s` : "Send a new code"}
        </button>
        <button type="button" className="switch-button" onClick={onUseDifferentEmail}>
          Use a different email
        </button>
      </div>
      <p className="verify-hint">Can't find it? Check spam. Codes expire after an hour.</p>
    </div>
  );
}
