"use client";

import { Space } from "antd";
import Image from "next/image";
import Link from "next/link";
import dayjs from "dayjs";
import { APP_SETTINGS } from "@/static/config";
import { usePathname } from "next/navigation";

// Only real, public pages — keeping dead links out of the footer (the same
// reason the nav is module-gated).
const FOOTER_LINKS = [
  { url: "/about", label: "About" },
  { url: "/methodology", label: "Methodology" },
  { url: "/feedback", label: "Contact" },
];

const Footer = ({ appName = APP_SETTINGS.title }) => {
  const pathname = usePathname();
  if (pathname === "/iframe/map") {
    return null;
  }
  return (
    <footer className="w-full px-0 py-6 bg-primary">
      <div className="container w-full text-primary-foreground text-base flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
        <div>
          <p>
            &copy; {dayjs().format("YYYY")} - {appName}
          </p>
        </div>
        <nav className="flex flex-row items-center gap-6">
          {FOOTER_LINKS.map((link) => (
            <Link
              key={link.url}
              href={link.url}
              className="text-primary-foreground hover:underline"
            >
              {link.label}
            </Link>
          ))}
        </nav>
        <div>
          <a href="https://akvo.org/" target="_blank">
            <Space size="middle">
              <p>Powered by </p>
              <Image
                src="/images/logo-akvo.png"
                alt="Akvo Foundation Logo"
                width={64}
                height={24}
              />
            </Space>
          </a>
        </div>
      </div>
    </footer>
  );
};

export default Footer;
