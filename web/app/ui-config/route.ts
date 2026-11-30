import { connection } from "next/server";

// Runtime UI config for the browser. WISPR_HOTKEY_LABEL deliberately has no NEXT_PUBLIC_
// prefix (those are frozen into the bundle at build time); this handler reads it on every
// request, so compose or a .env can change it without a rebuild.
export async function GET() {
  await connection();
  const label = (process.env.WISPR_HOTKEY_LABEL ?? "").trim();
  return Response.json(
    { wispr_hotkey_label: label || "your Wispr Flow shortcut" },
    { headers: { "Cache-Control": "no-store" } },
  );
}
