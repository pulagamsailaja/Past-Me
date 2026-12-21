// Turns Supabase Auth error messages into plain, actionable sentences.

export function friendlyCodeError(message: string): string {
  const text = message.toLowerCase();
  if (text.includes("expired") || text.includes("invalid")) {
    return "That code is wrong or has expired. Check the newest email, or send a new code.";
  }
  if (text.includes("rate limit") || text.includes("security purposes")) {
    return "Too many attempts. Wait a minute, then send a new code.";
  }
  return message;
}
