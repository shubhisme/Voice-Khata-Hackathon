import type { Metadata } from "next";

import { LoginForm } from "./LoginForm";

export const metadata: Metadata = {
  title: "Log in · Voice Khata",
};

export default function LoginPage() {
  return <LoginForm />;
}
