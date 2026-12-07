import { render } from "@testing-library/react";
import { MetricCard } from "@/components/DS";
import { TabButtons } from "@/components";

describe("DIH-10 Phase A components", () => {
  it("MetricCard renders label + value", () => {
    const { getByText } = render(<MetricCard label="Overdue" value={3} />);
    expect(getByText("Overdue")).toBeInTheDocument();
    expect(getByText("3")).toBeInTheDocument();
  });

  it("MetricCard is a button (keyboard-operable) when clickable", () => {
    const { getByRole } = render(
      <MetricCard label="Overdue" value={3} onClick={() => {}} active />,
    );
    const btn = getByRole("button");
    expect(btn).toHaveAttribute("aria-pressed", "true");
    // brand-driven active border uses the wizard var, not a hardcoded hex
    expect(btn.className).toContain("border-primary");
  });

  it("TabButtons renders options and marks the active tab", () => {
    const { getByText } = render(
      <TabButtons
        options={[
          { label: "Map", value: "map" },
          { label: "Table", value: "table" },
        ]}
        value="map"
        onChange={() => {}}
      />,
    );
    expect(getByText("Map")).toHaveAttribute("aria-selected", "true");
    expect(getByText("Table")).toHaveAttribute("aria-selected", "false");
  });

  it("matches snapshot", () => {
    const { container } = render(<MetricCard label="Reviewed" value={42} />);
    expect(container).toMatchSnapshot();
  });
});
