"use client";

import Image from "next/image";
import Link from "next/link";
import dayjs from "dayjs";
import { usePathname } from "next/navigation";
import { APP_SETTINGS, FOOTER_LINK_COLUMNS } from "@/static/config";

const Footer = ({ appName = APP_SETTINGS.title }) => {
  const pathname = usePathname();
  if (pathname === "/iframe/map") {
    return null;
  }
  return (
    <footer className="w-full bg-white border-t border-t-neutral-300 flex flex-col items-center gap-16 pt-16 print:hidden">
      {/* `container px-4` is the one content column the whole app shares — the
          raw container (max 1536) with a slim 16px gutter, i.e. ~1504px wide.
          National Overview, DashboardLayout's <main> and every page column
          (max-w-[1504px]) use the same, so the footer lines up with the content
          above it on every surface. */}
      <div className="container mx-auto w-full px-4 flex flex-col gap-10 lg:flex-row lg:justify-between">
        <p className="w-full max-w-[320px] text-base text-[#606060]">
          {APP_SETTINGS.about}
        </p>

        <div className="flex gap-8">
          {FOOTER_LINK_COLUMNS.map((col) => (
            <div key={col.title} className="flex flex-col gap-4 w-40">
              <p className="text-sm font-medium text-[#333333]">{col.title}</p>
              <div className="flex flex-col gap-3">
                {col.links.map((l) => (
                  <Link
                    key={l.label}
                    href={l.url}
                    className="text-sm text-[#606060] hover:text-primary"
                  >
                    {l.label}
                  </Link>
                ))}
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="w-full bg-primary">
        <div className="container mx-auto w-full px-4 py-10 flex flex-row items-center justify-between gap-4 text-primary-foreground text-sm">
          <p>
            &copy; {dayjs().format("YYYY")} - {appName}
          </p>
          <a
            href="https://akvo.org/"
            target="_blank"
            rel="noopener noreferrer"
            className="flex flex-row items-center gap-4"
          >
            <span>Powered by</span>
            <Image
              src="/images/logo-akvo.png"
              alt="Akvo Foundation Logo"
              width={64}
              height={24}
            />
          </a>
        </div>
      </div>
    </footer>
  );
};

export default Footer;
