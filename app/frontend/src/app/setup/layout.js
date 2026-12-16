"use client";

import { useMemo } from "react";
import { Steps } from "antd";
import { usePathname } from "next/navigation";

const steps = [
  { id: 1, label: "Step 1: Application Setup", href: "/setup/step-1" },
  { id: 2, label: "Step 2: Bounding Box Setup", href: "/setup/step-2" },
  { id: 3, label: "Step 3: Users Setup", href: "/setup/step-3" },
];

const InstallLayout = ({ children }) => {
  const pathName = usePathname();

  const activeIndex = useMemo(() => {
    const step = steps.find((s) => s.href === pathName);
    return step ? steps.indexOf(step) : null;
  }, [pathName]);

  return (
    <div className="w-full min-h-[calc(100vh-73px)] bg-brandTint">
      <div className="mx-auto w-full max-w-5xl px-4 py-10 flex flex-col gap-6">
        <div className="flex flex-col gap-2 text-center">
          <h1 className="text-[28px] leading-[42px] font-bold text-[#333333]">
            Drought-Map Hub installation wizard
          </h1>
          <p className="text-sm text-[#606060]">
            Configure your instance step by step to get the hub running.
          </p>
        </div>

        {activeIndex !== null && (
          <div className="w-full flex justify-center">
            <Steps current={activeIndex} className="w-full max-w-3xl px-2">
              {steps.map((step) => (
                <Steps.Step key={step.id} title={step.label} />
              ))}
            </Steps>
          </div>
        )}

        <main className="w-full border border-cardBorder bg-white p-5 sm:p-8">
          {children}
        </main>
      </div>
    </div>
  );
};

export default InstallLayout;
