import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { UploadWorkspace } from "./UploadWorkspace";

describe("UploadWorkspace", () => {
  it("renders the professional upload intake state", () => {
    const markup = renderToStaticMarkup(
      React.createElement(UploadWorkspace, {
        accessToken: "token",
        onSessionExpired: () => undefined,
        projectId: "project-1",
      }),
    );

    expect(markup).toContain("Bring your data into focus.");
    expect(markup).toContain("Secure data intake");
    expect(markup).toContain("Upload checklist");
    expect(markup).toContain("What happens next");
    expect(markup).toContain("Validated before storage");
  });
});
