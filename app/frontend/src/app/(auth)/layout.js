import { auth } from "@/lib";
import { LogoSection, PublicShell } from "@/components";

// Login / forgot-password / reset-password are public pages: REF renders them
// inside the public shell (Navbar + LogoSection), not a bare card. The hub does
// the same here — each public page carries its own Navbar (D-A1), and the
// global Footer comes from the root layout.
const AuthLayout = async ({ children }) => {
  const session = await auth.getSession();
  return (
    <PublicShell
      session={session}
      className="w-full min-h-screen bg-white flex flex-col"
    >
      <div className="container w-full flex-1">{children}</div>
      <LogoSection />
    </PublicShell>
  );
};

export default AuthLayout;
