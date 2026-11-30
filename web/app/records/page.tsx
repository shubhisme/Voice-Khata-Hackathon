import type { Metadata } from "next";
import { Suspense } from "react";

import { RecordsView } from "./RecordsView";

export const metadata: Metadata = {
  title: "Purane Records · Voice Khata",
};

// The client view reads the URL (useSearchParams), so it sits inside a Suspense boundary.
export default function RecordsPage() {
  return (
    <Suspense fallback={null}>
      <RecordsView />
    </Suspense>
  );
}
