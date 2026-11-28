import type { Metadata } from "next";

import { StatusView } from "./StatusView";

export const metadata: Metadata = {
  title: "Status · Voice Khata",
};

export default function StatusPage() {
  return <StatusView />;
}
