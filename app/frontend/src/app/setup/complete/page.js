import React from "react";
import { Button } from "antd";

const CompletePage = () => {
  return (
    <div className="flex flex-col items-center gap-4 text-center">
      <h2 className="text-xl font-semibold text-[#333333]">Setup complete</h2>
      <p className="w-full max-w-2xl text-base text-[#606060]">
        Congratulations! You have successfully completed the Drought Map Hub
        setup wizard. Thank you for configuring your application.
      </p>
      <p className="w-full max-w-2xl text-sm text-[#606060]">
        Click the button below to proceed to the login page.
      </p>
      {/* href (not next/link) → native full-page load so RootLayout re-reads
          the freshly-set SiteConfig theme and applies the selected colour. */}
      <Button type="primary" size="large" href="/login">
        Go to Login
      </Button>
    </div>
  );
};

export default CompletePage;
