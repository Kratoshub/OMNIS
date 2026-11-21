import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ToolsPage } from "../pages/ToolsPage";

const apiMock = vi.hoisted(() => ({
  tools: vi.fn(),
}));

vi.mock("../api/client", () => ({
  api: { tools: apiMock.tools },
}));

const sampleTool = {
  name: "read_file",
  description: "Read a file within the selected project.",
  input_schema: { type: "object", properties: { path: { type: "string" } } },
  output_schema: { type: "object", properties: { content: { type: "string" } } },
  risk_classification: "read_only",
  destructive: false,
};

describe("tools catalog", () => {
  beforeEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it("shows declared capabilities and their schemas", async () => {
    apiMock.tools.mockResolvedValue([sampleTool]);

    render(<ToolsPage />);

    expect(await screen.findByRole("heading", { name: "read_file" })).toBeInTheDocument();
    expect(document.querySelector(".tool-risk")).toHaveTextContent("read only");
    expect(screen.getByText("Non-destructive capability")).toBeInTheDocument();
    fireEvent.click(screen.getByText("Input schema"));
    expect(screen.getByText(/"path"/)).toBeInTheDocument();
  });

  it("filters registered tools by name and description", async () => {
    apiMock.tools.mockResolvedValue([
      sampleTool,
      { ...sampleTool, name: "search_project", description: "Search project files." },
    ]);

    render(<ToolsPage />);
    await screen.findByRole("heading", { name: "read_file" });
    fireEvent.change(screen.getByRole("searchbox", { name: "Search tools" }), {
      target: { value: "search project" },
    });

    expect(screen.getByRole("heading", { name: "search_project" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "read_file" })).not.toBeInTheDocument();
  });

  it("summarizes declared access and filters tools by risk", async () => {
    apiMock.tools.mockResolvedValue([
      sampleTool,
      {
        ...sampleTool,
        name: "delete_file",
        description: "Delete a file from the selected project.",
        risk_classification: "high",
        destructive: true,
      },
    ]);

    render(<ToolsPage />);

    await screen.findByRole("heading", { name: "read_file" });
    const summary = screen.getByRole("region", { name: "Tool access summary" });
    expect(Array.from(summary.querySelectorAll("strong"), (item) => item.textContent))
      .toEqual(["2", "1", "1"]);
    expect(screen.getByText("Destructive capability")).toBeInTheDocument();

    fireEvent.change(screen.getByRole("combobox", { name: "Risk classification" }), {
      target: { value: "high" },
    });

    expect(screen.getByRole("heading", { name: "delete_file" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "read_file" })).not.toBeInTheDocument();
    expect(screen.getByText("1 of 2")).toBeInTheDocument();
  });

  it("clears search and risk filters when no tools match", async () => {
    apiMock.tools.mockResolvedValue([sampleTool]);

    render(<ToolsPage />);
    await screen.findByRole("heading", { name: "read_file" });
    fireEvent.change(screen.getByRole("searchbox", { name: "Search tools" }), {
      target: { value: "missing" },
    });

    fireEvent.click(screen.getByRole("button", { name: "Clear filters" }));

    expect(screen.getByRole("heading", { name: "read_file" })).toBeInTheDocument();
    expect(screen.getByRole("searchbox", { name: "Search tools" })).toHaveValue("");
    expect(screen.getByRole("combobox", { name: "Risk classification" })).toHaveValue("all");
  });

  it("shows the load failure and retries the request", async () => {
    apiMock.tools.mockRejectedValueOnce(new Error("Service unavailable"))
      .mockResolvedValueOnce([sampleTool]);

    render(<ToolsPage />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Service unavailable");
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));

    await waitFor(() => expect(apiMock.tools).toHaveBeenCalledTimes(2));
    expect(await screen.findByRole("heading", { name: "read_file" })).toBeInTheDocument();
  });
});
