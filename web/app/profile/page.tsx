import type { Metadata } from "next";

import { ProfileForm } from "./ProfileForm";

export const metadata: Metadata = {
  title: "Profile · Voice Khata",
};

export default function ProfilePage() {
  return <ProfileForm />;
}
