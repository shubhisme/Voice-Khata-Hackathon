import type { Metadata } from "next";

import { LegacyRedirect } from "../records/LegacyRedirect";

export const metadata: Metadata = {
  title: "Purane Records · Voice Khata",
};

// The customer phone moved into Purane Records (WhatsApp sub-tab).
export default function PhonePage() {
  return <LegacyRedirect from="phone" />;
}
