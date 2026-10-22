import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import {
  DatasetWorkspace,
  PreviewView,
  ProfileView,
  type RequestFailure,
} from "./DatasetWorkspace";
import type {
  DatasetProfile,
  PreviewResponse,
  ProfileResponse,
} from "@/lib/api/datasets";

const profile: DatasetProfile = {
  profile_version: "1.0",
  row_count: 2,
  column_count: 2,
  missing_value_count: 1,
  missing_value_percent: 25,
  duplicate_row_count: 0,
  columns: [
    {
      name: "order_id",
      position: 1,
      inferred_type: "string",
      non_null_count: 2,
      missing_count: 0,
      missing_percent: 0,
      distinct_count: 2,
      numeric_summary: null,
      categorical_summary: {
        distinct_count: 2,
        top_values: [
          { value: "A-1", count: 1 },
          { value: "B-2", count: 1 },
        ],
      },
      anomalies: [],
    },
    {
      name: "amount",
      position: 2,
      inferred_type: "integer",
      non_null_count: 1,
      missing_count: 1,
      missing_percent: 50,
      distinct_count: 1,
      numeric_summary: {
        minimum: 10,
        maximum: 10,
        mean: 10,
        median: 10,
        p25: 10,
        p75: 10,
      },
      categorical_summary: null,
      anomalies: [],
    },
  ],
  anomalies: [],
};

const succeededProfile: ProfileResponse = {
  dataset_id: "dataset-1",
  status: "succeeded",
  run: null,
  profile,
  error_code: null,
};

const preview: PreviewResponse = {
  dataset_id: "dataset-1",
  version: 1,
  page: 2,
  page_size: 2,
  total_rows: 4,
  total_pages: 2,
  columns: [
    { name: "order_id", inferred_type: "string" },
    { name: "amount", inferred_type: "integer" },
  ],
  rows: [
    { order_id: "C-3", amount: 20 },
    { order_id: "D-4", amount: null },
  ],
};

function render(element: React.ReactElement) {
  return renderToStaticMarkup(element);
}

describe("DatasetWorkspace state rendering", () => {
  it("shows the profile and preview loading states on first render", () => {
    const profileMarkup = render(
      React.createElement(DatasetWorkspace, {
        accessToken: "token",
        datasetId: "dataset-1",
        onSessionExpired: () => undefined,
        projectId: "project-1",
        view: "profile",
      }),
    );
    const previewMarkup = render(
      React.createElement(DatasetWorkspace, {
        accessToken: "token",
        datasetId: "dataset-1",
        onSessionExpired: () => undefined,
        projectId: "project-1",
        view: "preview",
      }),
    );

    expect(profileMarkup).toContain('aria-label="Loading dataset profile"');
    expect(previewMarkup).toContain('aria-label="Loading dataset preview"');
  });

  it("renders a populated profile with its deterministic issue panel", () => {
    const markup = render(
      React.createElement(ProfileView, {
        dataset: null,
        datasetId: "dataset-1",
        loading: false,
        onRetryProfile: () => undefined,
        profile,
        profileError: null,
        profileResponse: succeededProfile,
        projectId: "project-1",
      }),
    );

    expect(markup).toContain("Columns summary");
    expect(markup).toContain("Possible issues");
    expect(markup).toContain("Deterministic quality report");
  });

  it("renders empty and error profile states with recovery context", () => {
    const emptyProfile: DatasetProfile = { ...profile, row_count: 0 };
    const failure: RequestFailure = {
      code: "PROFILE_FAILED",
      message: "The quality profile could not be completed.",
      nextStep: "Retry the profile.",
      requestId: "req_profile_1",
    };

    const emptyMarkup = render(
      React.createElement(ProfileView, {
        dataset: null,
        datasetId: "dataset-1",
        loading: false,
        onRetryProfile: () => undefined,
        profile: emptyProfile,
        profileError: null,
        profileResponse: { ...succeededProfile, profile: emptyProfile },
        projectId: "project-1",
      }),
    );
    const errorMarkup = render(
      React.createElement(ProfileView, {
        dataset: null,
        datasetId: "dataset-1",
        loading: false,
        onRetryProfile: () => undefined,
        profile: null,
        profileError: failure,
        profileResponse: null,
        projectId: "project-1",
      }),
    );

    expect(emptyMarkup).toContain("No profile data yet");
    expect(errorMarkup).toContain("The quality profile could not be completed.");
    expect(errorMarkup).toContain("req_profile_1");
  });

  it("renders populated preview rows and pagination metadata", () => {
    const markup = render(
      React.createElement(PreviewView, {
        dataset: null,
        error: null,
        loading: false,
        onPageChange: () => undefined,
        onPageSizeChange: () => undefined,
        pageSize: 2,
        preview,
      }),
    );

    expect(markup).toContain("C-3");
    expect(markup).toContain("Showing");
    expect(markup).toContain("Page 2 of 2");
    expect(markup).toContain("Previous preview page");
    expect(markup).toContain("Next preview page");
  });

  it("renders the empty preview state", () => {
    const markup = render(
      React.createElement(PreviewView, {
        dataset: null,
        error: null,
        loading: false,
        onPageChange: () => undefined,
        onPageSizeChange: () => undefined,
        pageSize: 10,
        preview: { ...preview, rows: [], total_rows: 0, total_pages: 0 },
      }),
    );

    expect(markup).toContain("No data preview available");
  });
});
