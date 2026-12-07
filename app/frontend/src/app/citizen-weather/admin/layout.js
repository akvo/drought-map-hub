import { UserContextProvider } from "@/context";
import { auth } from "@/lib";
import CWModuleGate from "../ModuleGate";

// The CS-manager admin surface. Like REF, it does NOT use the DashboardLayout
// shell — the pages render their own PageHeader + "Back to admin" links. It
// provides the user/abilities context so the pages' <Can a="CitizenScience">
// gates resolve; the real authorization is enforced by the backend
// (IsCitizenScienceManager -> 403). Signed-in access is required by middleware.
const CitizenWeatherAdminLayout = async ({ children }) => {
  const session = await auth.getSession();
  const abilities = session?.abilities || [];
  return (
    <UserContextProvider {...session} abilities={abilities}>
      <CWModuleGate>{children}</CWModuleGate>
    </UserContextProvider>
  );
};

export default CitizenWeatherAdminLayout;
