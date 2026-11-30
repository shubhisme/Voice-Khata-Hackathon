import type { Metadata } from "next";

import { LegacyRedirect } from "../records/LegacyRedirect";

export const metadata: Metadata = {
  title: "Purane Records · Voice Khata",
};

// The customers list moved into Purane Records (customer khata, Naam sub-tab).
export default function CustomersPage() {
  return <LegacyRedirect from="customers" />;
}
