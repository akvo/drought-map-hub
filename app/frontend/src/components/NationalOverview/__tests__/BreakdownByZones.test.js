import { render } from "@testing-library/react";
import BreakdownByZones from "@/components/NationalOverview/BreakdownByZones";

describe("BreakdownByZones visibility (DIH-2 D-4)", () => {
  it("renders nothing when neither grouping has zone data", () => {
    const { container } = render(
      <BreakdownByZones regionsData={null} climaticData={null} />,
    );
    expect(container).toBeEmptyDOMElement();
  });

  it("renders nothing when both groupings have empty zone arrays", () => {
    const empty = { zones: { data: [] } };
    const { container } = render(
      <BreakdownByZones regionsData={empty} climaticData={empty} />,
    );
    expect(container).toBeEmptyDOMElement();
  });
});
