"use client";

import Navbar from "./Navbar";

/**
 * Authenticated/admin shell. DIH-10 D-A1 originally kept a minimal "Dashboard"
 * bar here, but the v2-porting punch-list (#4 container not aligned, #5 menu
 * not synced with REF) called for parity with REF's AppShell: admin pages now
 * wear the same full <Navbar> as the public surfaces (nav tabs + the REF-synced
 * profile dropdown). The green bar is full-width like the public navbar, and
 * the content sits in the same 1280-wide column as every page, so the header
 * no longer misaligns with it. Footer is rendered once by the root layout.
 */
const DashboardLayout = ({ user, children }) => (
  <div className="w-full min-h-screen">
    <Navbar session={user} />
    <main className="w-full container px-4">{children}</main>
  </div>
);

export default DashboardLayout;
