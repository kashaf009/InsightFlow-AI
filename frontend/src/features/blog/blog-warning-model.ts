const WARNING_MESSAGES: Record<string, string> = {
  merge_validation_failed:
    "Some sections were combined using a safe fallback. Review the article flow before publishing.",
  quality_repair_exhausted:
    "Automatic quality checks could not fully resolve every issue. Review the draft for accuracy and polish.",
  quality_review_unavailable:
    "Automated quality review was unavailable. Review the draft before publishing.",
  article_sequence_incomplete:
    "Some planned sections were unavailable, so the article may be missing parts. Review completeness before publishing.",
  worker_failed:
    "A section draft needed recovery during generation. Review the affected sections for completeness.",
  image_decider_unavailable:
    "Image planning used a fallback decision. Review image placement if needed.",
  image_prompt_refinement_unavailable:
    "Image prompts used the initial plan without extra refinement.",
  image_provider_unavailable:
    "Images could not be generated because the image service was unavailable.",
  image_generation_failed:
    "Some images could not be generated. The text draft is still available.",
  image_storage_unavailable:
    "Generated images could not be saved. The text draft is still available.",
  image_cover_fallback: "A cover image fallback was used for this article.",
  research_unavailable:
    "Live research was unavailable. Review factual claims before publishing.",
};

export type BlogWarningDisplay = {
  code: string;
  message: string;
};

function humanizeWarningCode(code: string): string {
  const normalized = code.trim().replace(/[_-]+/g, " ");
  if (!normalized) return "An issue occurred during generation.";
  return normalized.charAt(0).toUpperCase() + normalized.slice(1);
}

function warningMessage(code: string): string {
  const direct = WARNING_MESSAGES[code];
  if (direct) return direct;
  if (code.startsWith("missing_section:")) {
    return "A planned section was missing and was filled with a placeholder. Review the article structure.";
  }
  if (code.startsWith("duplicate_section:")) {
    return "A duplicate section draft was detected and merged. Review section flow for repetition.";
  }
  return humanizeWarningCode(code);
}

/** Map raw backend warning codes to stable, reader-safe notes. */
export function formatBlogWarnings(warnings: string[]): BlogWarningDisplay[] {
  const seen = new Set<string>();
  const formatted: BlogWarningDisplay[] = [];
  for (const raw of warnings) {
    if (typeof raw !== "string") continue;
    const code = raw.trim();
    if (!code) continue;
    const key = code.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    formatted.push({ code, message: warningMessage(key) });
  }
  return formatted;
}
