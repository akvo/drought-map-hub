import { Footer, LogoSection } from "@/components";
import "./citizen-weather.css";
import { cwThemeVars } from "@/static/cw-theme";
import CWModuleGate from "../ModuleGate";

export const metadata = {
  title: "Citizen Science Weather",
  description: "Monthly weather readings from community volunteers",
};

// Bare, full-screen observer shell: NO dashboard/nav chrome. The observer app
// is reached by a magic link, so it stands on its own — just the themed
// container, the logo band and the footer.
const CitizenWeatherLayout = ({ children }) => {
  return (
    <>
      <div className="cw-app" style={cwThemeVars}>
        <CWModuleGate>{children}</CWModuleGate>
        <div className="w-full bg-white border-t border-cardBorder">
          <LogoSection />
        </div>
      </div>
      <Footer />
    </>
  );
};

export default CitizenWeatherLayout;
