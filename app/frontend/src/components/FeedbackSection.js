"use client";

import Link from "next/link";
import { Button } from "antd";
import { useAppContext } from "@/context/AppContextProvider";
import { APP_SETTINGS } from "@/static/config";

const FeedbackSection = () => {
  const ctx = useAppContext();
  const appName = ctx?.appConfig?.name || APP_SETTINGS.title;
  return (
    <div className="feedback-section py-16 bg-blue-100 rounded-lg shadow-md flex flex-col items-center justify-center">
      <h2 className="text-2xl font-bold mb-2">Your Feedback Matters</h2>
      <p className="mb-4 text-center">
        Get in touch with us for support or feedback on {appName}.
      </p>
      <Link href="/feedback">
        <Button type="primary" size="large">
          Leave feedback
        </Button>
      </Link>
    </div>
  );
};

export default FeedbackSection;
