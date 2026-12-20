import Navbar from "./Navbar";
import LogoSection from "./LogoSection";

/**
 * Shared chrome for PUBLIC routes: renders the one public <Navbar> above the
 * page content. This is the hub's scoped equivalent of REF's AppShell — the
 * navbar lives in a single component instead of being copy-pasted into every
 * public page (which is how it used to drift per-route).
 *
 * Scope note: the hub's authenticated/admin routes (publications, reviews,
 * validations, settings, …) are shelled separately by DashboardLayout and must
 * NOT get this navbar, so this is a per-page wrapper rather than a root-layout
 * shell. `session` is passed in by each page (a server component that already
 * resolved it); `className` keeps each page's existing outer-wrapper classes.
 *
 * The org-logo band (LogoSection) is bottom chrome shared by every public
 * route, so it lives here once (before the root-layout <Footer>) instead of
 * being hand-added per page, which is how it used to drift (the national
 * overview was missing it). Admin routes (DashboardLayout) and the bare
 * iframe/observer shells don't use PublicShell, so they're unaffected.
 */
const PublicShell = ({
  session,
  children,
  className = "w-full min-h-screen",
}) => (
  <div className={className}>
    <Navbar session={session} />
    {children}
    <LogoSection />
  </div>
);

export default PublicShell;
