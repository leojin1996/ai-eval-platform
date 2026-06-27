import { render, screen } from "@testing-library/react";
import { StatusPill, PassRateBar, MetricCard, PageTopbar } from "./ui";

it("StatusPill shows label", () => {
  render(<StatusPill status="completed" />);
  expect(screen.getByText(/completed/i)).toBeInTheDocument();
});
it("PassRateBar renders rounded percent", () => {
  render(<PassRateBar rate={0.875} />);
  expect(screen.getByText("88%")).toBeInTheDocument();
});
it("MetricCard shows label and value", () => {
  render(<MetricCard label="Total Runs" value="5" />);
  expect(screen.getByText("Total Runs")).toBeInTheDocument();
  expect(screen.getByText("5")).toBeInTheDocument();
});
it("PageTopbar renders only the title area", () => {
  render(<PageTopbar title="Datasets" />);
  expect(screen.getByRole("heading", { name: "Datasets" })).toBeInTheDocument();
  expect(screen.queryByLabelText(/search datasets/i)).not.toBeInTheDocument();
});
