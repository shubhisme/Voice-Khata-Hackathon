import type { Metadata } from "next";
import { Suspense } from "react";

import { KhataView } from "./KhataView";

export const metadata: Metadata = {
  title: "Khata · Voice Khata",
};

// A thin server page. KhataView reads ?prefill= on the client, so it sits in a Suspense
// boundary (useSearchParams needs one).
export default function KhataPage() {
  return (
    <Suspense fallback={null}>
      <KhataView />
    </Suspense>
  );
}
