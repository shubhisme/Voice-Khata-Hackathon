import type { Metadata } from "next";

import { CustomersView } from "./CustomersView";

export const metadata: Metadata = {
  title: "Customers · Voice Khata",
};

export default function CustomersPage() {
  return <CustomersView />;
}
