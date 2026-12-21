import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { friendlyCodeError } from "../lib/authErrors";
import VerifyEmailCode from "./VerifyEmailCode";

function setup(overrides: Partial<Parameters<typeof VerifyEmailCode>[0]> = {}) {
  const props = {
    email: "sailaja+test@example.com",
    verify: vi.fn(async () => null as string | null),
    resend: vi.fn(async () => null as string | null),
    onUseDifferentEmail: vi.fn(),
    ...overrides,
  };
  render(<VerifyEmailCode {...props} />);
  return props;
}

describe("VerifyEmailCode", () => {
  it("names the email the code went to", () => {
    setup();
    expect(screen.getByText("sailaja+test@example.com")).toBeInTheDocument();
  });

  it("verifies the digits the user typed, ignoring spaces", async () => {
    const props = setup();

    await userEvent.type(screen.getByLabelText("Code from your email"), "123 456");
    await userEvent.click(screen.getByRole("button", { name: "Verify and continue" }));

    expect(props.verify).toHaveBeenCalledWith("sailaja+test@example.com", "123456");
  });

  it("keeps the button disabled until at least 6 digits are entered", async () => {
    setup();
    const button = screen.getByRole("button", { name: "Verify and continue" });

    await userEvent.type(screen.getByLabelText("Code from your email"), "12345");
    expect(button).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Code from your email"), "6");
    expect(button).toBeEnabled();
  });

  it("explains a wrong or expired code", async () => {
    setup({ verify: vi.fn(async () => "Token has expired or is invalid") });

    await userEvent.type(screen.getByLabelText("Code from your email"), "000000");
    await userEvent.click(screen.getByRole("button", { name: "Verify and continue" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("That code is wrong or has expired.");
  });

  it("waits 60 seconds before a new code can be sent, then sends one", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const props = setup();
      const resend = screen.getByRole("button", { name: /Send a new code in 60s/ });
      expect(resend).toBeDisabled();

      // The countdown ticks once a second; step through the minute like real time would.
      for (let second = 0; second < 61; second++) {
        await act(async () => {
          await vi.advanceTimersByTimeAsync(1000);
        });
      }
      const ready = screen.getByRole("button", { name: "Send a new code" });
      expect(ready).toBeEnabled();

      await act(async () => {
        ready.click();
      });
      expect(props.resend).toHaveBeenCalledWith("sailaja+test@example.com");
      expect(await screen.findByRole("status")).toHaveTextContent("A new code is on its way.");
      expect(screen.getByRole("button", { name: /Send a new code in 60s/ })).toBeDisabled();
    } finally {
      vi.useRealTimers();
    }
  });

  it("lets the user go back and use a different email", async () => {
    const props = setup();

    await userEvent.click(screen.getByRole("button", { name: "Use a different email" }));

    expect(props.onUseDifferentEmail).toHaveBeenCalledOnce();
  });
});

describe("friendlyCodeError", () => {
  it.each([
    ["Token has expired or is invalid", "That code is wrong or has expired."],
    ["For security purposes, you can only request this after 42 seconds.", "Too many attempts."],
    ["Email rate limit exceeded", "Too many attempts."],
    ["Something else", "Something else"],
  ])("maps %j", (message, expected) => {
    expect(friendlyCodeError(message)).toContain(expected);
  });
});
