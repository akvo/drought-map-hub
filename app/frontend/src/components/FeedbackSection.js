"use client";

import Link from "next/link";
import { Button } from "antd";
import { useAppContext } from "@/context/AppContextProvider";
import { APP_SETTINGS } from "@/static/config";

const FeedbackSection = () => {
  const ctx = useAppContext();
  const appName = ctx?.appConfig?.name || APP_SETTINGS.title;
  return (
    // print:hidden — a "get in touch" CTA is chrome on paper.
    <div className="relative w-full overflow-hidden bg-primary p-8 flex items-start justify-between gap-8 print:hidden">
      {/* Topo pattern: source is gray lines on white, so invert + screen drops
          the white bg (brand colour preserved) and shows lines as faint
          highlights. */}
      <div
        aria-hidden
        className="absolute inset-0 bg-dhi-pattern bg-cover bg-center pointer-events-none [filter:invert(1)] [mix-blend-mode:screen]"
      />
      <div className="relative flex flex-col gap-2 max-w-3xl text-primary-foreground">
        <h2 className="text-2xl font-bold leading-[30px]">
          Your Feedback Matters
        </h2>
        <p className="text-base leading-6">
          Get in touch with us for support or feedback on {appName}.
        </p>
      </div>
      <Link href="/feedback" className="relative shrink-0">
        {/* Solid white on the teal bar: a default/ghost button reads as
            low-contrast white-on-teal (issue 3). White bg + primary text are
            the same tokens the navbar uses for legible contrast. */}
        <Button className="!bg-primary-foreground !text-primary !border-primary-foreground font-semibold hover:!opacity-90">
          Get in touch
        </Button>
      </Link>
    </div>
  );
};

export default FeedbackSection;
