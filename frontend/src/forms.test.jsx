import React from "react";
import { describe, expect, it, vi, afterEach } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { AppState, Form, Budget } from "./ui";
import { minor, decimal, cash } from "./api";
import { BillForm, Suggestions } from "./Ledger";

afterEach(cleanup);
const t = {
  id: 1,
  budget: 10000,
  currency: "INR",
  total: 1234,
  members: [
    { id: 1, name: "Ada" },
    { id: 2, name: "Ravi" },
  ],
  suggestions: [{ sender: 1, recipient: 2, amount: 101 }],
};
const wrap = (child) => (
  <AppState.Provider value={{ me: { id: 1 }, notify: vi.fn() }}>
    {child}
  </AppState.Provider>
);
it("round trips minor units including different currency scales", () => {
  expect(minor("0.29", "USD")).toBe(29);
  expect(minor("7.501", "KWD")).toBe(7501);
  expect(decimal(29, "USD")).toBe("0.29");
  expect(cash(-1, "INR")).toBe("INR -0.01");
  expect(() => minor("0.01", "JPY")).toThrow();
  expect(() => minor("1e-5", "INR")).toThrow();
});
it("displays totals and computed obligations", () => {
  render(
    wrap(
      <>
        <Budget t={t} />
        <Suggestions t={t} />
      </>,
    ),
  );
  expect(screen.getByText("INR 12.34")).toBeVisible();
  expect(screen.getByText("INR 87.66 left")).toBeVisible();
  expect(screen.getByText(/Ada → Ravi/)).toHaveTextContent("INR 1.01");
});
it("prevents invalid exact amounts", async () => {
  const submit = vi.fn();
  render(wrap(<BillForm t={t} bill={{}} change={submit} />));
  for (const [label, value] of [
    ["Expense title", "Food"],
    ["Amount (INR)", "20"],
    ["Split method", "exact"],
    ["Share for Ada", "12"],
    ["Share for Ravi", "10"],
  ]) {
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
  }
  fireEvent.click(screen.getByText("Save expense"));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Shares must equal",
  );
  expect(submit).not.toHaveBeenCalled();
});
it("renders an API failure and re-enables the form", async () => {
  render(
    <Form
      title="Submit"
      submit={async () => {
        throw Error("Invalid credentials");
      }}
    />,
  );
  fireEvent.click(screen.getByText("Submit"));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Invalid credentials",
  );
  expect(screen.getByText("Submit")).toBeEnabled();
});
