import { redirect } from "next/navigation";

// The old profile page is now Settings (DESIGN.md section 0).
export default function ProfilePage() {
  redirect("/settings");
}
