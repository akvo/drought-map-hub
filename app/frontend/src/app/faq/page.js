import { auth, getAppConfig } from "@/lib";
import {
  ContentSection,
  FeedbackSection,
  Navbar,
  PageHeader,
  SectionLine,
} from "@/components";
import { APP_SETTINGS } from "@/static/config";

// Stub FAQ (generic). Content is instance-agnostic; swap the answers per client
// as needed.
const FAQ_ITEMS = [
  {
    q: "What is the Combined Drought Indicator (CDI)?",
    a: "The CDI combines four drought-relevant datasets — ESI, EVI2, SPI and soil moisture — into a single monthly map that reflects overall drought severity relative to each location's long-term history.",
  },
  {
    q: "How often are the maps updated?",
    a: "A new CDI map is produced each month, published one to two months in arrears while the system waits for the slowest input dataset to become available.",
  },
  {
    q: "Who validates the maps before they are published?",
    a: "A Technical Working Group reviews each map and provides expert feedback; only validated maps are published to the public.",
  },
  {
    q: "What do the drought classes mean?",
    a: "Classes range from Normal through D0–D4 (Exceptional Drought) and are based on CDI percentiles — see the Methodology page for the full breakdown.",
  },
  {
    q: "How can I give feedback?",
    a: "Use the Contact link or the feedback form on any page to reach the team with questions or corrections.",
  },
];

const FaqPage = async () => {
  const session = await auth.getSession();
  const appConfig = await getAppConfig();
  const appName = appConfig?.name || APP_SETTINGS.title;

  return (
    <div className="w-full min-h-screen">
      <Navbar session={session} />
      <div className="container w-full">
        <PageHeader
          title="Frequently asked questions"
          description={`Answers to common questions about ${appName} and the CDI.`}
        />
        <ContentSection>
          <dl className="flex flex-col gap-6">
            {FAQ_ITEMS.map((item) => (
              <div key={item.q} className="flex flex-col gap-1">
                <dt className="text-base font-semibold text-[#333333]">
                  {item.q}
                </dt>
                <dd className="text-sm leading-6 text-[#606060]">{item.a}</dd>
              </div>
            ))}
          </dl>
        </ContentSection>
        <SectionLine />
        <div className="my-8">
          <FeedbackSection />
        </div>
      </div>
    </div>
  );
};

export default FaqPage;
