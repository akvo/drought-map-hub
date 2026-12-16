import React from "react";
import Link from "next/link";
import { Button } from "antd";

const InstallPage = () => {
  return (
    <div className="flex flex-col items-center gap-4 text-center">
      <h2 className="text-xl font-semibold text-[#333333]">
        Welcome to the Drought Map Hub setup
      </h2>
      <p className="w-full max-w-2xl text-base text-[#606060]">
        This wizard guides you through the initial configuration to get your
        Drought Map Hub up and running.
      </p>
      <ul className="list-disc list-inside text-left text-[#606060] max-w-3xl">
        <li>Step 1: Application Configuration</li>
        <li>Step 2: Bounding Box Configuration</li>
        <li>Step 3: Users Management</li>
      </ul>
      <Link href="/setup/step-1">
        <Button type="primary" size="large">
          Go to Setup
        </Button>
      </Link>
    </div>
  );
};

export default InstallPage;
