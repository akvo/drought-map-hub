import { render } from "@testing-library/react";
import { DroughtScore, ConfidenceBadge } from "@/components/DS";

// DIH-10 Phase A: themed-colour snapshots for the brand-driven DS primitives.
// (ReviewerAvatar is AntD-based and crashes jsdom's ResizeObserver, so it is
// covered by the review/validation surface tests instead of a unit snapshot.)
describe("DIH-10 DS primitives", () => {
  it("DroughtScore renders a category badge", () => {
    const { container } = render(<DroughtScore level={3} />);
    expect(container).toMatchSnapshot();
  });

  it("DroughtScore renders a dash for an absent level", () => {
    const { getByText } = render(<DroughtScore level={null} />);
    expect(getByText("—")).toBeInTheDocument();
  });

  it("ConfidenceBadge renders a band", () => {
    const { container } = render(<ConfidenceBadge band="high" />);
    expect(container).toMatchSnapshot();
  });

  it("ConfidenceBadge renders a dash when the band is absent (weather off)", () => {
    const { container } = render(<ConfidenceBadge band={null} />);
    expect(container).toMatchSnapshot();
  });
});
