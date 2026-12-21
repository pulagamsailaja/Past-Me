import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import ResetPasswordWithCode from "./ResetPasswordWithCode";

const EMAIL = "sailaja+reset@example.com";

function setup(overrides: Partial<Parameters<typeof ResetPasswordWithCode>[0]> = {}) {
  const props = {
    initialEmail: EMAIL,
    sendCode: vi.fn(async () => null as string | null),
    verifyCode: vi.fn(async () => null as string | null),
    setNewPassword: vi.fn(async () => null as string | null),
    onCancel: vi.fn(),
    ...overrides,
  };
  render(<ResetPasswordWithCode {...props} />);
  return props;
}

async function goToCodeStep() {
  await userEvent.click(screen.getByRole("button", { name: "Send code" }));
  await screen.findByLabelText("Code from your email");
}

async function goToPasswordStep() {
  await goToCodeStep();
  await userEvent.type(screen.getByLabelText("Code from your email"), "654321");
  await userEvent.click(screen.getByRole("button", { name: "Continue" }));
  await screen.findByLabelText("New password");
}

describe("ResetPasswordWithCode", () => {
  it("runs the whole reset: send code, verify it, save the new password", async () => {
    const props = setup();

    await goToPasswordStep();
    await userEvent.type(screen.getByLabelText("New password"), "brand-new-pass");
    await userEvent.type(screen.getByLabelText("Confirm new password"), "brand-new-pass");
    await userEvent.click(screen.getByRole("button", { name: "Save password and continue" }));

    expect(props.sendCode).toHaveBeenCalledWith(EMAIL);
    expect(props.verifyCode).toHaveBeenCalledWith(EMAIL, "654321");
    expect(props.setNewPassword).toHaveBeenCalledWith("brand-new-pass");
  });

  it("says the same thing whether or not the account exists", async () => {
    setup();

    await goToCodeStep();

    expect(screen.getByRole("status")).toHaveTextContent(`If an account exists for ${EMAIL}, a code is on its way.`);
  });

  it("stays on the code step when the code is wrong", async () => {
    const props = setup({ verifyCode: vi.fn(async () => "Token has expired or is invalid") });

    await goToCodeStep();
    await userEvent.type(screen.getByLabelText("Code from your email"), "000000");
    await userEvent.click(screen.getByRole("button", { name: "Continue" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("That code is wrong or has expired.");
    expect(screen.queryByLabelText("New password")).not.toBeInTheDocument();
    expect(props.setNewPassword).not.toHaveBeenCalled();
  });

  it("checks the new password before saving it", async () => {
    const props = setup();
    await goToPasswordStep();

    await userEvent.type(screen.getByLabelText("New password"), "abc");
    await userEvent.type(screen.getByLabelText("Confirm new password"), "abc");
    await userEvent.click(screen.getByRole("button", { name: "Save password and continue" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Use at least 6 characters.");

    await userEvent.clear(screen.getByLabelText("New password"));
    await userEvent.clear(screen.getByLabelText("Confirm new password"));
    await userEvent.type(screen.getByLabelText("New password"), "brand-new-pass");
    await userEvent.type(screen.getByLabelText("Confirm new password"), "brand-new-typo");
    await userEvent.click(screen.getByRole("button", { name: "Save password and continue" }));
    expect(screen.getByRole("alert")).toHaveTextContent("The two passwords don't match.");

    expect(props.setNewPassword).not.toHaveBeenCalled();
  });

  it("shows why saving failed and lets the user try again", async () => {
    const setNewPassword = vi
      .fn<(password: string) => Promise<string | null>>()
      .mockResolvedValueOnce("New password should be different from the old password.")
      .mockResolvedValueOnce(null);
    setup({ setNewPassword });
    await goToPasswordStep();

    await userEvent.type(screen.getByLabelText("New password"), "same-old-pass");
    await userEvent.type(screen.getByLabelText("Confirm new password"), "same-old-pass");
    await userEvent.click(screen.getByRole("button", { name: "Save password and continue" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("different from the old password");

    await userEvent.click(screen.getByRole("button", { name: "Save password and continue" }));
    expect(setNewPassword).toHaveBeenCalledTimes(2);
  });

  it("can go back to log in before the code is verified", async () => {
    const props = setup();

    await userEvent.click(screen.getByRole("button", { name: "Back to log in" }));

    expect(props.onCancel).toHaveBeenCalledOnce();
  });
});
