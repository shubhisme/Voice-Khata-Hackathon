import Link from "next/link";

export default function Home() {
  return (
    <section className="stack">
      <h1>Voice Khata</h1>
      <p className="lead">
        One sentence in, udhaar logged. A text and voice-first credit ledger for kirana
        shopkeepers.
      </p>
      <p className="muted">
        This build is the skeleton (feature 12): the stack boots and reports which integrations
        are real or mocked. Login, the ledger and WhatsApp are not built yet.
      </p>
      <p>
        <Link href="/status" className="button">
          View integration status
        </Link>
      </p>
    </section>
  );
}
