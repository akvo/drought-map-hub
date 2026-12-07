"use client";

import { useModule } from "@/lib/useModule";

// CitizenWeather belongs to the optional `weather` module (DIH-2/3). When the
// operator has not enabled it, the whole surface is withheld client-side — the
// same gate the backend enforces by 404'ing the weather endpoints. When no
// modules are configured at all, useModule returns true (everything on).
const CWModuleGate = ({ children }) => {
  const weatherOn = useModule("weather");
  if (!weatherOn) {
    return (
      <div className="w-full min-h-[60vh] flex items-center justify-center p-8 text-center">
        <p className="text-sm text-[#606060]">
          Citizen Science Weather is not enabled on this instance.
        </p>
      </div>
    );
  }
  return children;
};

export default CWModuleGate;
