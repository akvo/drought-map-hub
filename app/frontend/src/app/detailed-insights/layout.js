import { auth } from "@/lib";
import { PublicShell } from "@/components";
import InsightsContextProvider from "@/context/InsightsContextProvider";
import InsightsShell from "./InsightsShell";

/**
 * Server component so it can read the session directly — the same shape
 * app/layout.js uses to hand `session` to AppShell. Only "is there a session
 * at all" is needed here (to show/hide the signed-in-only tabs), never the
 * role.
 */
const DetailedInsightsLayout = async ({ children }) => {
  const session = await auth.getSession();

  return (
    <PublicShell session={session} className="w-full">
      <InsightsContextProvider>
        <InsightsShell isSignedIn={Boolean(session)}>{children}</InsightsShell>
      </InsightsContextProvider>
    </PublicShell>
  );
};

export default DetailedInsightsLayout;
