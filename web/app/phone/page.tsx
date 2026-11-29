import type { Metadata } from "next";

import { PhoneView } from "./PhoneView";

export const metadata: Metadata = {
  title: "Customer phone · Voice Khata",
};

export default function PhonePage() {
  return <PhoneView />;
}
