import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { IntelligenceReport, parseIntelligenceReport } from "../components/IntelligenceReport";

describe("OMNIS V2 Intelligence Response Rendering System", () => {
  it("transforms Document Analysis markdown into a structured Document Intelligence Report with zero raw ### headings", () => {
    const raw = [
      "### GCF 5TH SEM Sheet Overview",
      "This spreadsheet tracks 5th semester GCF records across four structured sheets.",
      "",
      "**Key Findings:**",
      "- **Sheet Structure**: Contains Table 1, Sheet1, Sheet2, and Sheet3 (1000x26 grid each).",
      "- **Risk**: Missing summary formulas on Sheet3 may hide attendance gaps.",
      "- **Recommended Action**: Verify column headers before importing into Project Brain.",
    ].join("\n");

    const parsed = parseIntelligenceReport(
      raw,
      "What did you understand from this document?",
      ["Google Sheet GCF 5TH SEM.txt"],
      {},
      "hospital",
    );

    expect(parsed.domain).toBe("document");
    expect(parsed.badge).toBe("DOCUMENT INTELLIGENCE");
    expect(parsed.title).toBe("GCF 5TH SEM Sheet Overview");
    expect(parsed.sections.length).toBe(1);
    expect(parsed.insights.length).toBeGreaterThanOrEqual(2);
    expect(parsed.insights.some((i) => i.kind === "risk")).toBe(true);
    expect(parsed.insights.some((i) => i.kind === "action")).toBe(true);

    const onRunFollowUp = vi.fn();
    render(
      <MemoryRouter>
        <IntelligenceReport
          content={raw}
          userPrompt="What did you understand from this document?"
          userAttachments={["Google Sheet GCF 5TH SEM.txt"]}
          activeProjectName="hospital"
          memoryCount={154}
          googleConnected
          modelName="llama3:8b"
          confidenceLabel="96%"
          onRunFollowUp={onRunFollowUp}
        />
      </MemoryRouter>,
    );

    expect(screen.getByTestId("intelligence-report")).toHaveAttribute("data-report-domain", "document");
    expect(screen.getByText(/DOCUMENT INTELLIGENCE/)).toBeInTheDocument();
    expect(screen.getByText("EXECUTIVE SUMMARY")).toBeInTheDocument();
    expect(screen.getByText("GCF 5TH SEM Sheet Overview")).toBeInTheDocument();
    // Ensure raw markdown headings are never shown in Report View
    expect(screen.queryByText(/###/)).not.toBeInTheDocument();

    // Test suggested action callback
    fireEvent.click(screen.getByRole("button", { name: /Identify key risks/i }));
    expect(onRunFollowUp).toHaveBeenCalledWith("Identify key risks and gaps in this document");

    // Progressive Disclosure: Raw view is hidden by default until user clicks "Show Analysis →"
    expect(screen.queryByRole("button", { name: "Raw" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByTestId("ir-show-analysis-toggle"));
    fireEvent.click(screen.getByRole("button", { name: "Raw" }));
    expect(screen.getByRole("button", { name: /Report View/i })).toBeInTheDocument();
  });

  it("transforms Google Workspace summary into a Google Workspace Intelligence Report", () => {
    const raw = [
      "### Real-Time Google Workspace Summary (`siva@example.com`)",
      "",
      "**Gmail Inbox (2 matched):**",
      "- **Hospital API Spec Review** (From: lead@example.com) · `unread`",
      "- **Sprint Planning** (From: pm@example.com) · `read`",
      "",
      "**Google Drive, Docs & Forms (1 matched):**",
      "- **Hospital Architecture Doc** (Google Doc)",
    ].join("\n");

    const parsed = parseIntelligenceReport(
      raw,
      "Check my Google Workspace for recent emails and docs",
      [],
      { google_suite: { status: "ANSWERED" } },
      "hospital",
    );

    expect(parsed.domain).toBe("google");
    expect(parsed.badge).toBe("GOOGLE WORKSPACE INTELLIGENCE");
    expect(parsed.sections.length).toBe(2);
    expect(parsed.sections[0].items.length).toBe(2);
    expect(parsed.sections[0].items[0].label).toBe("Hospital API Spec Review");
  });

  it("renders Morning/Afternoon Briefing as a Briefing Card with metric chips", () => {
    const raw = "Welcome back. Afternoon Briefing: 0 approval(s) need your decision, 3 active mission(s), and 8 open task(s). Tell me what you'd like to build, review, or resume.";
    const parsed = parseIntelligenceReport(raw, "hi", [], {}, "hospital");

    expect(parsed.domain).toBe("briefing");
    expect(parsed.compact).toBe(false);
    expect(parsed.insights.length).toBeGreaterThanOrEqual(3);
  });
});
