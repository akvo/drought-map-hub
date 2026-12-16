import React from "react";
import Link from "next/link";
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
      <Link href="/login">
        <Button type="primary" size="large">
          Go to Login
        </Button>
      </Link>
    </div>
  );
};

export default CompletePage;
