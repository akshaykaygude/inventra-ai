// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { MemoryRouter } from "react-router-dom";
import App from "../app/App";
import { WorkspaceProvider } from "../app/session";
import { Badge, Empty } from "../components/ui";
afterEach(cleanup);
test("a protected deep link only renders the sign-in form when signed out", async () => {
  render(
    <MemoryRouter initialEntries={["/inventory"]}>
      <WorkspaceProvider>
        <App />
      </WorkspaceProvider>
    </MemoryRouter>,
  );
  expect(
    await screen.findByRole("heading", { name: "Sign in to Inventra AI" }),
  ).toBeTruthy();
  expect(screen.queryByRole("heading", { name: "Inventory" })).toBeNull();
});
test("empty and warning states communicate in text", () => {
  render(
    <>
      <Empty title="No publication" />
      <Badge value="WARNING" />
    </>,
  );
  expect(screen.getByText("No publication")).toBeTruthy();
  expect(screen.getByText("WARNING")).toBeTruthy();
});
