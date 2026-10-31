"use client";

import Link from "next/link";
import {
  type ChangeEvent,
  type DragEvent,
  type KeyboardEvent,
  type RefObject,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";
import React from "react";

import {
  ApiError,
  getDataset,
  getRun,
  uploadDataset,
  type Dataset,
  type IngestionRun,
} from "@/lib/api/datasets";

import { WorkspaceShell } from "@/features/workspace/WorkspaceShell";

type UploadStage = "idle" | "selected" | "uploading" | "processing" | "success" | "error";

type UploadError = {
  code?: string;
  message: string;
  nextStep: string;
  requestId?: string;
  runId?: string;
};

const MAX_UPLOAD_BYTES = 50 * 1024 * 1024;
const POLL_INTERVAL_MS = 1000;
const ACCEPTED_EXTENSIONS = [".csv", ".xlsx"];

export function UploadWorkspace({
  accessToken,
  onSessionExpired,
  projectId,
}: {
  accessToken: string;
  onSessionExpired: () => void;
  projectId: string;
}) {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [stage, setStage] = useState<UploadStage>("idle");
  const [isDragActive, setIsDragActive] = useState(false);
  const [showDatasetDetails, setShowDatasetDetails] = useState(false);
  const [worksheet, setWorksheet] = useState("");
  const [availableWorksheets, setAvailableWorksheets] = useState<string[]>([]);
  const [dataset, setDataset] = useState<Dataset | null>(null);
  const [run, setRun] = useState<IngestionRun | null>(null);
  const [error, setError] = useState<UploadError | null>(null);

  const handleSessionError = useCallback(
    (requestError: unknown) => {
      if (
        requestError instanceof ApiError &&
        (requestError.status === 401 || requestError.code === "AUTH_REQUIRED")
      ) {
        onSessionExpired();
        return true;
      }
      return false;
    },
    [onSessionExpired],
  );

  const resetUpload = useCallback(() => {
    setFile(null);
    setStage("idle");
    setWorksheet("");
    setAvailableWorksheets([]);
    setDataset(null);
    setRun(null);
    setError(null);
    setShowDatasetDetails(false);
    if (fileInputRef.current) fileInputRef.current.value = "";
  }, []);

  const selectFile = useCallback((nextFile: File | undefined) => {
    if (!nextFile) return;

    const extension = getFileExtension(nextFile.name);
    if (!ACCEPTED_EXTENSIONS.includes(extension)) {
      setFile(null);
      setStage("error");
      setError({
        code: "UNSUPPORTED_FILE_TYPE",
        message: "Only CSV and XLSX files are supported.",
        nextStep: "Choose a .csv or macro-free .xlsx file, then retry.",
      });
      return;
    }

    if (nextFile.size > MAX_UPLOAD_BYTES) {
      setFile(null);
      setStage("error");
      setError({
        code: "FILE_TOO_LARGE",
        message: "The selected file is larger than the 50 MB upload limit.",
        nextStep: "Choose a smaller CSV or XLSX file, then retry.",
      });
      return;
    }

    setFile(nextFile);
    setStage("selected");
    setWorksheet("");
    setAvailableWorksheets([]);
    setDataset(null);
    setRun(null);
    setError(null);
    setShowDatasetDetails(false);
  }, []);

  const handleUpload = useCallback(async () => {
    if (!file) return;

    setStage("uploading");
    setError(null);

    try {
      const uploaded = await uploadDataset(
        accessToken,
        projectId,
        file,
        isXlsx(file) && worksheet ? worksheet : undefined,
      );
      setDataset(uploaded);
      setAvailableWorksheets(uploaded.dataset_schema?.available_worksheets ?? []);
      setRun(uploaded.ingestion_run);
      setStage(uploaded.ingestion_run ? "processing" : "success");
    } catch (requestError) {
      if (handleSessionError(requestError)) return;

      if (requestError instanceof ApiError) {
        const choices = availableWorksheetsFrom(requestError);
        if (choices.length > 0) {
          setAvailableWorksheets(choices);
          setWorksheet((current) => current || choices[0]);
          setStage("selected");
        } else {
          setStage("error");
        }
        setError({
          code: requestError.code,
          message: requestError.message,
          nextStep: requestError.nextStep,
          requestId: requestError.requestId,
        });
      } else {
        setStage("error");
        setError({
          message: "The upload could not be completed.",
          nextStep: "Check your connection and try again.",
        });
      }
    }
  }, [accessToken, file, handleSessionError, projectId, worksheet]);

  useEffect(() => {
    if (stage !== "processing" || !run?.id) return;

    let cancelled = false;
    let timeoutId: number | undefined;
    const ingestionRunId = run.id;

    async function poll() {
      try {
        const latestRun = await getRun(accessToken, ingestionRunId);
        if (cancelled) return;

        setRun(latestRun);
        if (latestRun.status === "succeeded") {
          if (latestRun.dataset_id) {
            try {
              const refreshedDataset = await getDataset(
                accessToken,
                latestRun.dataset_id,
              );
              if (!cancelled) setDataset(refreshedDataset);
            } catch (refreshError) {
              if (handleSessionError(refreshError)) return;
            }
          }
          if (!cancelled) setStage("success");
          return;
        }

        if (latestRun.status === "failed" || latestRun.status === "interrupted") {
          setStage("error");
          setError({
            code: latestRun.error_code ?? "RUN_FAILED",
            runId: latestRun.id,
            message:
              latestRun.status === "interrupted"
                ? "Ingestion stopped before the file could be prepared."
                : "The file was stored, but ingestion could not be completed.",
            nextStep: "Try the upload again. Your original file remains unchanged.",
          });
          return;
        }

        timeoutId = window.setTimeout(() => void poll(), POLL_INTERVAL_MS);
      } catch (pollError) {
        if (cancelled) return;
        if (handleSessionError(pollError)) return;

        setStage("error");
        setError(
          pollError instanceof ApiError
            ? {
                code: pollError.code,
                message: "We could not read the ingestion status.",
                nextStep: pollError.nextStep,
                requestId: pollError.requestId,
              }
            : {
                message: "We could not read the ingestion status.",
                nextStep: "Check your connection and try again.",
              },
        );
      }
    }

    void poll();
    return () => {
      cancelled = true;
      if (timeoutId !== undefined) window.clearTimeout(timeoutId);
    };
  }, [accessToken, handleSessionError, run?.id, stage]);

  return (
    <WorkspaceShell
      activeSection="datasets"
      datasetsHref={`/projects/${encodeURIComponent(projectId)}/datasets/upload`}
      projectId={projectId}
    >
      <div className="mx-auto flex w-full max-w-[1180px] flex-col gap-8 px-5 py-8 sm:px-6 lg:gap-10 lg:px-10 lg:py-12">
        <header className="flex flex-col gap-6 border-b border-[#e3e3dd] pb-8 md:flex-row md:items-end md:justify-between">
          <div className="flex max-w-3xl flex-col gap-3">
            <nav
              aria-label="Breadcrumb"
              className="flex items-center gap-2 text-[12px] text-[#717973]"
            >
              <Link className="hover:text-[#1b1c19]" href="/projects">
                Projects
              </Link>
              <span aria-hidden="true" className="text-[#c1c8c1]">
                /
              </span>
              <span>Project workspace</span>
              <span aria-hidden="true" className="text-[#c1c8c1]">
                /
              </span>
              <span className="font-medium text-[#1b1c19]">Upload</span>
            </nav>
            <div className="flex flex-wrap items-center gap-3">
              <span className="inline-flex items-center gap-2 rounded-full bg-[#d2e8d8]/65 px-3 py-1 text-[12px] font-semibold text-[#2f5844]">
                <span
                  aria-hidden="true"
                  className="h-1.5 w-1.5 rounded-full bg-[#47715b]"
                />
                Secure data intake
              </span>
              <span className="text-[12px] text-[#717973]">Private to this project</span>
            </div>
            <h1 className="font-display text-[36px] font-normal leading-[1.08] tracking-[-0.03em] text-[#1b1c19] sm:text-[46px]">
              Bring your data into focus.
            </h1>
            <p className="max-w-2xl text-[14px] leading-6 text-[#414943] sm:text-[16px]">
              Upload a clean CSV or Excel file and InsightFlow will validate the source,
              infer its structure, and prepare it for analysis.
            </p>
          </div>
          <div className="hidden shrink-0 items-center gap-2 text-right text-[12px] text-[#717973] md:flex">
            <span className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-[#efeee8] text-[#4f6356]">
              <span aria-hidden="true" className="home-icon text-[18px]">
                lock
              </span>
            </span>
            <span>
              <span className="block font-semibold text-[#1b1c19]">
                Protected workspace
              </span>
              <span className="block">Your original file stays unchanged</span>
            </span>
          </div>
        </header>

        <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1.45fr)_minmax(280px,0.75fr)]">
          <section
            aria-live="polite"
            aria-label="Upload status"
            aria-busy={stage === "uploading" || stage === "processing"}
          >
            {stage === "idle" ? (
              <InitialDropZone
                fileInputRef={fileInputRef}
                isDragActive={isDragActive}
                onChoose={() => fileInputRef.current?.click()}
                onDragEnter={() => setIsDragActive(true)}
                onDragLeave={() => setIsDragActive(false)}
                onDrop={(droppedFile) => {
                  setIsDragActive(false);
                  selectFile(droppedFile);
                }}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    fileInputRef.current?.click();
                  }
                }}
                onFileChange={(selectedFile) => selectFile(selectedFile)}
              />
            ) : stage === "selected" ||
              stage === "uploading" ||
              stage === "processing" ? (
              <SelectedFileCard
                availableWorksheets={availableWorksheets}
                error={error}
                file={file}
                isProcessing={stage === "processing"}
                isUploading={stage === "uploading"}
                onRemove={resetUpload}
                onSubmit={() => void handleUpload()}
                onWorksheetChange={setWorksheet}
                worksheet={worksheet}
              />
            ) : stage === "success" && dataset ? (
              <SuccessCard
                dataset={dataset}
                onShowDetails={() => setShowDatasetDetails((current) => !current)}
                onUploadAnother={resetUpload}
                showDetails={showDatasetDetails}
              />
            ) : (
              <FailureCard
                error={error}
                onRetry={() => setStage(file ? "selected" : "idle")}
              />
            )}
          </section>

          <UploadGuide />
        </div>

        <UploadContext />
      </div>
    </WorkspaceShell>
  );
}

function InitialDropZone({
  fileInputRef,
  isDragActive,
  onChoose,
  onDragEnter,
  onDragLeave,
  onDrop,
  onFileChange,
  onKeyDown,
}: {
  fileInputRef: RefObject<HTMLInputElement | null>;
  isDragActive: boolean;
  onChoose: () => void;
  onDragEnter: () => void;
  onDragLeave: () => void;
  onDrop: (file: File | undefined) => void;
  onFileChange: (file: File | undefined) => void;
  onKeyDown: (event: KeyboardEvent<HTMLDivElement>) => void;
}) {
  return (
    <div className="flex flex-col items-center">
      <div
        className={`group flex w-full cursor-pointer flex-col items-center rounded-2xl border border-dashed p-6 text-center shadow-[0_1px_3px_rgba(20,32,25,0.03)] transition-all duration-200 sm:p-10 ${
          isDragActive
            ? "border-[#2f5844] bg-[#efeee8] ring-4 ring-[#d2e8d8]/55"
            : "border-[#aab4ac] bg-white hover:border-[#2f5844] hover:bg-[#f5f4ee]"
        }`}
        onClick={onChoose}
        onDragEnter={(event) => {
          event.preventDefault();
          onDragEnter();
        }}
        onDragLeave={(event) => {
          event.preventDefault();
          onDragLeave();
        }}
        onDragOver={(event) => event.preventDefault()}
        onDrop={(event: DragEvent<HTMLDivElement>) => {
          event.preventDefault();
          onDrop(event.dataTransfer.files[0]);
        }}
        onKeyDown={onKeyDown}
        role="button"
        tabIndex={0}
      >
        <input
          accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
          className="hidden"
          onChange={(event: ChangeEvent<HTMLInputElement>) =>
            onFileChange(event.target.files?.[0])
          }
          ref={fileInputRef}
          type="file"
        />
        <div className="mb-7 flex items-center gap-3 self-stretch text-left">
          <span className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-[#d2e8d8]/70 text-[#2f5844]">
            <span aria-hidden="true" className="home-icon text-[24px]">
              upload_file
            </span>
          </span>
          <div>
            <p className="text-[12px] font-semibold uppercase tracking-[0.12em] text-[#4f6356]">
              Source file
            </p>
            <p className="mt-1 text-[12px] text-[#717973]">
              Start with one file per dataset
            </p>
          </div>
        </div>
        <h2 className="font-display text-[25px] font-normal leading-8 tracking-[-0.02em] text-[#1b1c19] sm:text-[28px]">
          Drop your file here, or{" "}
          <button
            className="font-sans text-[16px] font-semibold text-[#2f5844] underline decoration-[#47715b]/40 underline-offset-4 hover:text-[#254f3b] hover:decoration-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2"
            onClick={(event) => {
              event.stopPropagation();
              onChoose();
            }}
            type="button"
          >
            choose a file
          </button>
        </h2>
        <p className="mt-3 max-w-md text-[13px] leading-5 text-[#717973]">
          We&apos;ll validate the file before it enters your workspace. XLSX worksheets
          can be selected after the file is scanned.
        </p>
        <div className="mt-6 flex flex-wrap items-center justify-center gap-2">
          <span className="rounded-md border border-[#c1c8c1] bg-[#efeee8] px-2.5 py-1 font-mono text-[11px] font-medium text-[#414943]">
            .CSV
          </span>
          <span className="rounded-md border border-[#c1c8c1] bg-[#efeee8] px-2.5 py-1 font-mono text-[11px] font-medium text-[#414943]">
            .XLSX
          </span>
          <span className="rounded-md border border-[#c1c8c1] bg-[#efeee8] px-2.5 py-1 text-[11px] font-medium text-[#414943]">
            Up to 50 MB
          </span>
        </div>
      </div>
      <div className="mt-4 flex items-center gap-1.5 text-[12px] text-[#717973]">
        <span aria-hidden="true" className="home-icon text-[16px]">
          verified_user
        </span>
        Validated before storage · original file remains immutable
      </div>
    </div>
  );
}

function SelectedFileCard({
  availableWorksheets,
  error,
  file,
  isProcessing,
  isUploading,
  onRemove,
  onSubmit,
  onWorksheetChange,
  worksheet,
}: {
  availableWorksheets: string[];
  error: UploadError | null;
  file: File | null;
  isProcessing: boolean;
  isUploading: boolean;
  onRemove: () => void;
  onSubmit: () => void;
  onWorksheetChange: (worksheet: string) => void;
  worksheet: string;
}) {
  return (
    <div className="flex flex-col items-center">
      <div className="w-full max-w-2xl rounded-xl border border-[#e3e3dd] bg-white p-6 shadow-[0_1px_3px_rgba(20,32,25,0.04)] sm:p-8">
        <div className="flex items-start justify-between gap-4 border-b border-[#e3e3dd] pb-5">
          <div className="flex min-w-0 items-center gap-4">
            <span className="inline-flex h-11 w-11 shrink-0 flex-col items-center justify-center rounded-lg bg-[#d2e8d8]/60 text-[#2f5844]">
              <span aria-hidden="true" className="home-icon text-[20px]">
                {file && isXlsx(file) ? "table_chart" : "description"}
              </span>
              <span className="font-mono text-[9px] font-bold uppercase tracking-tight">
                {file ? getFileExtension(file.name).replace(".", "") : "file"}
              </span>
            </span>
            <div className="min-w-0">
              <p className="truncate font-mono text-[14px] font-semibold text-[#1b1c19]">
                {file?.name ?? "Selected file"}
              </p>
              <p className="mt-1 text-[12px] text-[#717973]">
                {file ? formatBytes(file.size) : "File details unavailable"} · Ready for
                ingestion
              </p>
            </div>
          </div>
          <button
            className="inline-flex shrink-0 items-center gap-1 rounded-md px-2 py-1 text-[12px] font-medium text-[#414943] transition-colors hover:bg-[#f5f4ee] hover:text-[#932a22] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
            disabled={isUploading || isProcessing}
            onClick={onRemove}
            type="button"
          >
            <span aria-hidden="true" className="home-icon text-[18px]">
              close
            </span>
            <span className="hidden sm:inline">Remove</span>
          </button>
        </div>

        {availableWorksheets.length > 0 ? (
          <div className="mt-5 flex flex-col gap-2 rounded-lg border border-[#e3e3dd] bg-[#f5f4ee]/60 p-3 sm:flex-row sm:items-center sm:justify-between">
            <label
              className="flex items-center gap-1.5 text-[12px] font-medium text-[#414943]"
              htmlFor="worksheet-select"
            >
              <span aria-hidden="true" className="home-icon text-[18px] text-[#4f6356]">
                layers
              </span>
              Worksheet to ingest
            </label>
            <select
              className="min-w-0 rounded-md border border-[#c1c8c1] bg-white px-3 py-2 text-[13px] text-[#1b1c19] outline-none transition-colors focus:border-[#2f5844] focus:ring-2 focus:ring-[#47715b]/20 sm:min-w-[220px]"
              id="worksheet-select"
              onChange={(event) => onWorksheetChange(event.target.value)}
              value={worksheet}
            >
              {availableWorksheets.map((sheet) => (
                <option key={sheet} value={sheet}>
                  {sheet}
                </option>
              ))}
            </select>
          </div>
        ) : null}

        {error ? <InlineUploadError error={error} /> : null}

        {isUploading || isProcessing ? (
          <div
            className="mt-6 flex flex-col gap-2"
            role="progressbar"
            aria-valuetext={statusCopy(isUploading, isProcessing)}
          >
            <div className="flex items-center justify-between gap-4 text-[12px] font-medium">
              <span className="flex items-center gap-1.5 text-[#1b1c19]">
                <span className="h-2 w-2 animate-pulse rounded-full bg-[#2f5844]" />
                {statusCopy(isUploading, isProcessing)}
              </span>
              <span className="font-mono text-[#2f5844]">
                {isUploading ? "Request" : "Run"}
              </span>
            </div>
            <div className="h-1.5 w-full overflow-hidden rounded-full bg-[#e9e8e2]">
              <div
                className={`h-full rounded-full bg-[#2f5844] transition-all duration-500 ${
                  isUploading ? "w-1/3" : "w-2/3"
                }`}
              />
            </div>
          </div>
        ) : null}

        <div className="mt-6 flex items-center justify-end gap-3 border-t border-[#e3e3dd] pt-5">
          {isProcessing ? (
            <span className="text-[12px] text-[#717973]">
              This page will update when ingestion finishes.
            </span>
          ) : (
            <button
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-[#47715b] px-5 py-2.5 text-[14px] font-semibold text-white shadow-[0_1px_3px_rgba(20,32,25,0.08)] transition-colors hover:bg-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
              disabled={!file || isUploading}
              onClick={onSubmit}
              type="button"
            >
              <span aria-hidden="true" className="home-icon text-[18px]">
                {isUploading ? "progress_activity" : "upload_file"}
              </span>
              {isUploading
                ? "Uploading…"
                : availableWorksheets.length > 0
                  ? "Upload selected sheet"
                  : "Upload and verify"}
            </button>
          )}
        </div>
      </div>
      <div className="mt-4 flex items-center gap-1.5 text-[12px] text-[#717973]">
        <span aria-hidden="true" className="home-icon text-[16px]">
          lock_open_right
        </span>
        Your original file is never changed.
      </div>
    </div>
  );
}

function SuccessCard({
  dataset,
  onShowDetails,
  onUploadAnother,
  showDetails,
}: {
  dataset: Dataset;
  onShowDetails: () => void;
  onUploadAnother: () => void;
  showDetails: boolean;
}) {
  return (
    <div className="flex flex-col items-center">
      <div className="w-full max-w-2xl rounded-xl border border-[#e3e3dd] bg-white p-6 text-center shadow-[0_1px_3px_rgba(20,32,25,0.04)] sm:p-8">
        <span className="mb-4 inline-flex h-14 w-14 items-center justify-center rounded-full bg-[#d2e8d8] text-[#2f5844]">
          <span aria-hidden="true" className="home-icon text-[30px]">
            check_circle
          </span>
        </span>
        <div className="mx-auto mb-2 inline-flex items-center gap-1.5 rounded bg-[#d2e8d8]/70 px-2.5 py-1 text-[12px] font-medium text-[#2f5844]">
          <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-[#2f5844]" />
          Upload complete and verified
        </div>
        <h2 className="font-display text-[28px] font-normal leading-9 tracking-[-0.01em] text-[#1b1c19]">
          Data ingested successfully
        </h2>
        <div className="mx-auto mt-5 w-full max-w-md rounded-lg border border-[#e3e3dd] bg-[#f5f4ee] px-4 py-3">
          <p className="truncate font-mono text-[14px] font-semibold text-[#1b1c19]">
            {dataset.source_filename}
          </p>
          <p className="mt-1 text-[12px] text-[#717973]">
            {formatCount(dataset.row_count)} records · {formatCount(dataset.column_count)}{" "}
            columns
          </p>
        </div>

        {showDetails ? <DatasetDetails dataset={dataset} /> : null}

        <div className="mt-6 flex flex-col items-center justify-center gap-3 sm:flex-row">
          <Link
            className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-[#47715b] px-6 py-2.5 text-[14px] font-semibold text-white shadow-[0_1px_3px_rgba(20,32,25,0.08)] transition-colors hover:bg-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2 sm:w-auto"
            href={`/projects/${encodeURIComponent(dataset.project_id)}/datasets/${encodeURIComponent(dataset.id)}/profile`}
          >
            <span>View data</span>
            <span aria-hidden="true" className="home-icon text-[18px]">
              arrow_forward
            </span>
          </Link>
          <button
            className="w-full rounded-lg px-4 py-2.5 text-[14px] text-[#414943] transition-colors hover:bg-[#f5f4ee] hover:text-[#1b1c19] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2 sm:w-auto"
            onClick={onShowDetails}
            type="button"
          >
            {showDetails ? "Hide upload details" : "Show upload details"}
          </button>
          <button
            className="w-full rounded-lg px-4 py-2.5 text-[14px] text-[#414943] transition-colors hover:bg-[#f5f4ee] hover:text-[#1b1c19] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2 sm:w-auto"
            onClick={onUploadAnother}
            type="button"
          >
            Upload another file
          </button>
        </div>
      </div>
      <div className="mt-4 flex items-center gap-1.5 text-[12px] text-[#717973]">
        <span aria-hidden="true" className="home-icon text-[16px]">
          lock_open_right
        </span>
        Your original file is never changed.
      </div>
    </div>
  );
}

function FailureCard({
  error,
  onRetry,
}: {
  error: UploadError | null;
  onRetry: () => void;
}) {
  return (
    <div className="flex flex-col items-center">
      <div className="w-full max-w-2xl rounded-xl border border-[#ffdad6] bg-white p-6 shadow-[0_1px_3px_rgba(20,32,25,0.04)] sm:p-8">
        <div className="flex items-start gap-4">
          <span className="mt-0.5 inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-[#ffdad6]/70 text-[#932a22]">
            <span aria-hidden="true" className="home-icon text-[24px]">
              error_outline
            </span>
          </span>
          <div className="flex min-w-0 flex-1 flex-col gap-1">
            <div className="inline-flex self-start rounded bg-[#ffdad6]/60 px-2 py-1 text-[12px] font-medium text-[#932a22]">
              Upload could not be completed
            </div>
            <h2 className="font-display text-[20px] font-normal leading-7 text-[#1b1c19]">
              {error?.message ?? "Something went wrong while preparing this file."}
            </h2>
            <p className="text-[14px] leading-6 text-[#414943]">
              {error?.nextStep ?? "Try the upload again."}
            </p>
          </div>
        </div>

        {error?.requestId || error?.runId || error?.code ? (
          <div className="mt-6 rounded-lg border border-[#e3e3dd] bg-[#f5f4ee] p-4 text-left">
            <span className="block text-[12px] text-[#717973]">Failure reference</span>
            <div className="mt-1 flex flex-col gap-1 font-mono text-[12px] text-[#414943]">
              {error.code ? <span>Error code: {error.code}</span> : null}
              {error.runId ? (
                <span className="select-all">Ingestion run: {error.runId}</span>
              ) : null}
              {error.requestId ? (
                <span className="select-all">Request ID: {error.requestId}</span>
              ) : null}
            </div>
          </div>
        ) : null}

        <div className="mt-6 flex justify-end border-t border-[#e3e3dd] pt-5">
          <button
            className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-[#47715b] px-6 py-2.5 text-[14px] font-semibold text-white shadow-[0_1px_3px_rgba(20,32,25,0.08)] transition-colors hover:bg-[#2f5844] focus:outline-none focus:ring-2 focus:ring-[#47715b] focus:ring-offset-2 sm:w-auto"
            onClick={onRetry}
            type="button"
          >
            <span aria-hidden="true" className="home-icon text-[18px]">
              restart_alt
            </span>
            Try again
          </button>
        </div>
      </div>
      <div className="mt-4 flex items-center gap-1.5 text-[12px] text-[#717973]">
        <span aria-hidden="true" className="home-icon text-[16px]">
          lock_open_right
        </span>
        Your original file is never changed.
      </div>
    </div>
  );
}

function InlineUploadError({ error }: { error: UploadError }) {
  return (
    <div
      className="mt-5 flex items-start gap-2 rounded-lg border border-[#ffdad6] bg-[#fdf0ee] p-3 text-left text-[12px] leading-5 text-[#93000a]"
      role="alert"
    >
      <span aria-hidden="true" className="home-icon mt-0.5 text-[16px]">
        error
      </span>
      <div>
        <p className="font-semibold">{error.message}</p>
        <p>{error.nextStep}</p>
      </div>
    </div>
  );
}

function UploadGuide() {
  return (
    <aside className="flex flex-col gap-4" aria-label="Upload guidance">
      <section className="rounded-2xl border border-[#e3e3dd] bg-white p-5 shadow-[0_1px_3px_rgba(20,32,25,0.04)] sm:p-6">
        <div className="flex items-start justify-between gap-4">
          <div>
            <p className="text-[12px] font-semibold uppercase tracking-[0.12em] text-[#4f6356]">
              Upload checklist
            </p>
            <h2 className="mt-2 font-display text-[22px] font-medium leading-7 tracking-[-0.02em] text-[#1b1c19]">
              Ready when you are.
            </h2>
          </div>
          <span className="inline-flex h-9 w-9 items-center justify-center rounded-full bg-[#d2e8d8]/70 text-[#2f5844]">
            <span aria-hidden="true" className="home-icon text-[20px]">
              checklist
            </span>
          </span>
        </div>

        <ul className="mt-5 flex flex-col gap-4">
          <GuideItem
            icon="description"
            title="CSV or XLSX"
            description="Tabular files only"
          />
          <GuideItem
            icon="data_usage"
            title="Up to 50 MB"
            description="Keep large files focused"
          />
          <GuideItem
            icon="lock"
            title="Private by default"
            description="Scoped to this project"
          />
        </ul>
      </section>

      <section className="rounded-2xl border border-[#d2e8d8] bg-[#edf6ef] p-5 sm:p-6">
        <div className="flex items-center gap-2 text-[12px] font-semibold uppercase tracking-[0.12em] text-[#2f5844]">
          <span aria-hidden="true" className="home-icon text-[18px]">
            route
          </span>
          What happens next
        </div>
        <ol className="mt-5 flex flex-col gap-0">
          <PipelineStep
            number="01"
            title="Validate"
            description="We check the format and file safety."
          />
          <PipelineStep
            number="02"
            title="Prepare"
            description="A clean, queryable version is created."
          />
          <PipelineStep
            number="03"
            title="Explore"
            description="Review the profile and preview your data."
            last
          />
        </ol>
      </section>
    </aside>
  );
}

function GuideItem({
  description,
  icon,
  title,
}: {
  description: string;
  icon: string;
  title: string;
}) {
  return (
    <li className="flex items-center gap-3">
      <span className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[#f5f4ee] text-[#4f6356]">
        <span aria-hidden="true" className="home-icon text-[18px]">
          {icon}
        </span>
      </span>
      <span className="min-w-0">
        <span className="block text-[13px] font-semibold text-[#1b1c19]">{title}</span>
        <span className="mt-0.5 block text-[12px] text-[#717973]">{description}</span>
      </span>
      <span aria-hidden="true" className="home-icon ml-auto text-[17px] text-[#47715b]">
        check
      </span>
    </li>
  );
}

function PipelineStep({
  description,
  last = false,
  number,
  title,
}: {
  description: string;
  last?: boolean;
  number: string;
  title: string;
}) {
  return (
    <li className="relative flex gap-3 pb-5 last:pb-0">
      {!last ? (
        <span
          aria-hidden="true"
          className="absolute left-[13px] top-7 h-[calc(100%-12px)] w-px bg-[#b9d7c1]"
        />
      ) : null}
      <span className="relative z-[1] inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-[#9bc5a6] bg-[#edf6ef] font-mono text-[10px] font-semibold text-[#2f5844]">
        {number}
      </span>
      <span className="pt-0.5">
        <span className="block text-[13px] font-semibold text-[#1b1c19]">{title}</span>
        <span className="mt-0.5 block text-[12px] leading-5 text-[#4f6356]">
          {description}
        </span>
      </span>
    </li>
  );
}

function DatasetDetails({ dataset }: { dataset: Dataset }) {
  const schema = dataset.dataset_schema;
  const run = dataset.ingestion_run;

  return (
    <div className="mt-5 border-t border-[#e3e3dd] pt-5 text-left">
      <dl className="grid gap-3 text-[12px] sm:grid-cols-2">
        <Detail label="Dataset" value={dataset.name} />
        <Detail
          label="Raw version"
          value={`v${dataset.raw_version.version} · ${dataset.raw_version.kind}`}
        />
        <Detail label="Ingestion" value={run?.status ?? "succeeded"} />
        <Detail label="Format" value={schema?.format?.toUpperCase() ?? "—"} />
        <Detail label="Encoding" value={schema?.encoding ?? "—"} />
        <Detail label="Worksheet" value={schema?.worksheet ?? "Not applicable"} />
      </dl>
      {schema?.columns.length ? (
        <div className="mt-4 rounded-lg bg-[#f5f4ee] p-3">
          <p className="text-[12px] font-medium text-[#414943]">Detected columns</p>
          <p className="mt-1 break-words font-mono text-[12px] text-[#717973]">
            {schema.columns.map((column) => column.name).join(" · ")}
          </p>
        </div>
      ) : null}
    </div>
  );
}

function Detail({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-[#717973]">{label}</dt>
      <dd className="mt-0.5 truncate font-medium text-[#1b1c19]">{value}</dd>
    </div>
  );
}

function UploadContext() {
  return (
    <div className="grid grid-cols-1 gap-3 border-t border-[#e3e3dd] pt-8 md:grid-cols-3 lg:gap-4">
      <ContextItem
        description="Uploads are validated before storage and remain behind the authenticated API boundary."
        icon="verified"
        title="Encrypted at rest"
      />
      <ContextItem
        description="Column names, formats, and worksheet context are returned from the validated upload."
        icon="auto_detect_voice"
        title="Automatic schema inference"
      />
      <ContextItem
        description="The raw source remains immutable while ingestion creates a separate derived version."
        icon="history"
        title="Immutable versioning"
      />
    </div>
  );
}

function ContextItem({
  description,
  icon,
  title,
}: {
  description: string;
  icon: string;
  title: string;
}) {
  return (
    <div className="flex flex-col gap-1 rounded-xl border border-[#e3e3dd] bg-white/60 p-4">
      <span className="flex items-center gap-1.5 text-[14px] font-semibold text-[#1b1c19]">
        <span aria-hidden="true" className="home-icon text-[18px] text-[#4f6356]">
          {icon}
        </span>
        {title}
      </span>
      <p className="text-[12px] leading-5 text-[#717973]">{description}</p>
    </div>
  );
}

function availableWorksheetsFrom(error: ApiError): string[] {
  const worksheets = error.details?.available_worksheets;
  if (!Array.isArray(worksheets)) return [];
  return worksheets.filter(
    (worksheet): worksheet is string => typeof worksheet === "string",
  );
}

function getFileExtension(filename: string): string {
  const extension = filename.toLowerCase().match(/\.[^.]+$/)?.[0];
  return extension ?? "";
}

function isXlsx(file: File): boolean {
  return getFileExtension(file.name) === ".xlsx";
}

function formatBytes(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function formatCount(value: number | null): string {
  return value === null ? "—" : new Intl.NumberFormat("en-US").format(value);
}

function statusCopy(isUploading: boolean, isProcessing: boolean): string {
  if (isUploading) return "Uploading and verifying schema integrity…";
  if (isProcessing) return "Ingestion run is preparing your dataset…";
  return "Preparing…";
}
