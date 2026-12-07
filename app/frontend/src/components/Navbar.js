"use client";

import { getProfileDropdownItems } from "@/lib";
import { useModule } from "@/lib/useModule";
import { Button, Dropdown } from "antd";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { UserCircle } from "./Icons";
import classNames from "classnames";
import { PUBLIC_MENU_ITEMS } from "@/static/config";

const NavItem = ({ pathname, url, label }) => {
  // The Link itself is the full-height flex item (matches REF). A nested
  // <button> would sit on the baseline of the inline <a> (~19px line box) and
  // not fill the 69px bar, leaving green gaps above/below the active tab.
  return (
    <Link
      href={url}
      className={classNames(
        "inline-flex items-center h-[69px] px-4 text-xs font-semibold text-primary-foreground transition-colors duration-300",
        {
          "bg-primary-active": pathname === url,
          "hover:bg-primary-active": pathname !== url,
        },
      )}
    >
      {label}
    </Link>
  );
};

const Navbar = ({ session }) => {
  const pathname = usePathname();
  const profileItems = getProfileDropdownItems(session, true);

  // Resolve every module a menu item can gate on up front — a hook can't run
  // inside the filter callback below (same pattern as InsightsShell).
  const moduleOn = {
    insights: useModule("insights"),
    activity: useModule("activity"),
  };

  const menuItems = PUBLIC_MENU_ITEMS.filter(
    (m) => (!m.authenticated || session) && (!m.module || moduleOn[m.module]),
  );
  const leftItems = menuItems.filter((m) => m.align !== "right");
  const rightItems = menuItems.filter((m) => m.align === "right");

  return (
    <div className="w-full bg-primary">
      <div className="w-full px-8 flex flex-row justify-between items-center">
        <nav className="flex flex-row items-center text-base">
          {leftItems.map((m, mx) => (
            <NavItem {...m} pathname={pathname} key={mx} />
          ))}
        </nav>

        <div className="flex flex-row items-center gap-4">
          <nav className="flex flex-row items-center text-base">
            {rightItems.map((m, mx) => (
              <NavItem {...m} pathname={pathname} key={mx} />
            ))}
          </nav>
          <div className="w-fit">
            {session ? (
              <Dropdown
                placement="bottomRight"
                menu={{
                  items: profileItems,
                }}
                trigger={["click"]}
                overlayClassName="dropdown-profile"
              >
                <a
                  role="button"
                  className="text-primary-foreground"
                  aria-label="Profile"
                >
                  <UserCircle size={32} />
                </a>
              </Dropdown>
            ) : (
              <Link href={"/login"}>
                <Button ghost>Login</Button>
              </Link>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export default Navbar;
