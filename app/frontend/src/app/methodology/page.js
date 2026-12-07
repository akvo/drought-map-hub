import { auth, getAppConfig } from "@/lib";
import {
  ContentSection,
  FeatureItem,
  FeedbackSection,
  Navbar,
  PageHeader,
  SectionLine,
} from "@/components";
import { DroughtScore } from "@/components/DS";
import { ADMIN_LABEL_DEFAULT } from "@/static/config";
import {
  categoriesConfig,
  heroConfig,
  indicatorsConfig,
  notesConfig,
} from "@/static/methodology";
import {
  AimOutlined,
  ClockCircleOutlined,
  CloudOutlined,
  ControlOutlined,
  DashboardOutlined,
  EnvironmentOutlined,
  FundOutlined,
} from "@ant-design/icons";

// No bespoke SVG assets ship with the generic hub, so step/indicator glyphs
// are AntD icons (FeatureItem renders them in the brand colour).
const INDICATOR_ICON = {
  esi: FundOutlined,
  evi2: EnvironmentOutlined,
  spi: CloudOutlined,
  sm: DashboardOutlined,
};
const NOTE_ICON = {
  relative: AimOutlined,
  weights: ControlOutlined,
  lag: ClockCircleOutlined,
};

/**
 * Static reference table. A plain <table>, not antd's — nothing here sorts,
 * filters or paginates, and antd's Table would drag the page over the client
 * boundary for a fixed lookup grid.
 */
const ReferenceTable = ({ columns, rows }) => (
  <div className="w-full overflow-x-auto border border-cardBorder">
    <table className="w-full min-w-[720px] text-left">
      <thead>
        <tr className="border-b border-cardBorder bg-neutral-50">
          {columns.map((col) => (
            <th
              key={col.key}
              style={col.width ? { width: col.width } : undefined}
              className="px-4 py-3 text-xs font-normal leading-[18px] text-textSecondary"
            >
              {col.label}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row, index) => (
          <tr
            key={index}
            className="border-b border-cardBorder last:border-b-0"
          >
            {columns.map((col) => (
              <td
                key={col.key}
                className="h-16 px-4 py-3 text-sm leading-5 text-textSecondary"
              >
                {col.type === "drought" ? (
                  <DroughtScore level={row[col.key]} />
                ) : (
                  row[col.key]
                )}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  </div>
);

const MethodologyPage = async () => {
  const session = await auth.getSession();
  const appConfig = await getAppConfig();
  const adminOne = appConfig?.admin_label?.one || ADMIN_LABEL_DEFAULT.one;

  // The map-generation step names the admin unit, so it is built here rather
  // than in the static content.
  const steps = [
    {
      title: "Data retrieval",
      description:
        "The system checks global sources and downloads the latest ESI, " +
        "EVI2, SPI and Soil Moisture data.",
    },
    {
      title: "Processing",
      description:
        "Computes percentile ranks and long-term trends using 40+ years of " +
        "data where available.",
    },
    {
      title: "Weight adjustment",
      description:
        "If needed, experts change the weight of each dataset depending on " +
        "data quality or relevance.",
    },
    {
      title: "CDI map generation",
      description: `Monthly drought maps are produced indicating the drought level per ${adminOne}.`,
    },
    {
      title: "Validation",
      description:
        "A Technical Working Group reviews the maps and provides expert " +
        "feedback.",
    },
    {
      title: "Publication",
      description:
        "Once validated, the CDI is published and made available to the " +
        "public on this platform.",
    },
  ];

  return (
    <div className="w-full min-h-screen">
      <Navbar session={session} />
      <div className="container w-full">
        <PageHeader
          title={heroConfig.title}
          description={heroConfig.description}
        />

        <ContentSection
          title={indicatorsConfig.title}
          description={indicatorsConfig.description}
        >
          <div className="grid grid-cols-1 gap-8 md:grid-cols-2">
            {indicatorsConfig.items.map((item) => (
              <FeatureItem
                key={item.key}
                icon={INDICATOR_ICON[item.key]}
                title={item.title}
                description={item.description}
                flex="row"
                titleClass="text-base font-semibold"
              />
            ))}
          </div>
        </ContentSection>

        <SectionLine />

        <ContentSection
          title={categoriesConfig.title}
          description={categoriesConfig.description}
        >
          <ReferenceTable
            columns={categoriesConfig.columns}
            rows={categoriesConfig.rows}
          />
        </ContentSection>

        <SectionLine />

        <ContentSection title="How the CDI is computed">
          <ol className="flex flex-col gap-4">
            {steps.map((step, index) => (
              <li key={step.title} className="flex gap-3">
                <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-primary text-sm font-semibold text-primary-foreground">
                  {index + 1}
                </span>
                <div className="flex flex-col gap-0.5">
                  <h3 className="text-base font-semibold text-[#333333]">
                    {step.title}
                  </h3>
                  <p className="text-sm leading-6 text-[#606060]">
                    {step.description}
                  </p>
                </div>
              </li>
            ))}
          </ol>
        </ContentSection>

        <SectionLine />

        <ContentSection
          title={notesConfig.title}
          description={notesConfig.description}
        >
          <div className="grid grid-cols-1 gap-8 md:grid-cols-3">
            {notesConfig.items.map((note) => (
              <FeatureItem
                key={note.key}
                icon={NOTE_ICON[note.key]}
                title={note.title}
                titleClass="text-base font-medium leading-6"
                flex="col"
              />
            ))}
          </div>
        </ContentSection>

        <div className="my-8">
          <FeedbackSection />
        </div>
      </div>
    </div>
  );
};

export default MethodologyPage;
