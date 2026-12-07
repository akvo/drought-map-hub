import { auth, getAppConfig } from "@/lib";
import {
  ContentSection,
  FeedbackSection,
  Navbar,
  PageHeader,
} from "@/components";
import { APP_SETTINGS } from "@/static/config";

// Stub privacy policy (generic placeholder). Replace with the client's own
// policy before a production deployment.
const PrivacyPolicyPage = async () => {
  const session = await auth.getSession();
  const appConfig = await getAppConfig();
  const appName = appConfig?.name || APP_SETTINGS.title;

  return (
    <div className="w-full min-h-screen">
      <Navbar session={session} />
      <div className="container w-full">
        <PageHeader
          title="Privacy policy"
          description={`How ${appName} handles your information.`}
        />
        <ContentSection>
          <div className="flex flex-col gap-4 text-sm leading-6 text-[#606060] max-w-3xl">
            <p>
              This is a placeholder privacy policy. Replace it with your
              organisation&rsquo;s own policy before a production deployment.
            </p>
            <p>
              {appName} publishes aggregated drought information for public use.
              The public maps and dashboards do not require an account and do
              not collect personal data from visitors.
            </p>
            <p>
              Registered users (reviewers and administrators) sign in with an
              email address and password, used only to authenticate access to
              the review and validation workflow.
            </p>
            <p>
              For questions about data handling, use the Contact link to reach
              the team.
            </p>
          </div>
        </ContentSection>
        <div className="my-8">
          <FeedbackSection />
        </div>
      </div>
    </div>
  );
};

export default PrivacyPolicyPage;
