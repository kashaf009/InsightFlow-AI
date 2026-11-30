import { describe, expect, it } from "vitest";

import {
  extractMarkdownToc,
  formatBlogDuration,
  hastText,
  isSafeHttpUrl,
  rehypeHeadingIds,
  resolvePreviewMarkdown,
  slugifyHeading,
} from "./blog-preview-model";

describe("slugifyHeading", () => {
  it("normalizes case, punctuation, and spacing", () => {
    expect(slugifyHeading("  Hello, World!  ")).toBe("hello-world");
    expect(slugifyHeading("What's new in 2026?")).toBe("whats-new-in-2026");
  });

  it("strips diacritics and falls back for empty input", () => {
    expect(slugifyHeading("Café résumé")).toBe("cafe-resume");
    expect(slugifyHeading("!!!")).toBe("section");
  });
});

describe("extractMarkdownToc", () => {
  it("keeps H2/H3 only, strips inline markup, and dedupes ids", () => {
    const toc = extractMarkdownToc(
      [
        "# Title",
        "## Intro",
        "### **Setup**",
        "#### Ignored",
        "## Intro",
        "## [Linked](https://example.com) heading",
      ].join("\n"),
    );

    expect(toc).toEqual([
      { id: "intro", title: "Intro", level: 2 },
      { id: "setup", title: "Setup", level: 3 },
      { id: "intro-1", title: "Intro", level: 2 },
      { id: "linked-heading", title: "Linked heading", level: 2 },
    ]);
  });

  it("returns nothing for a body without headings", () => {
    expect(extractMarkdownToc("Just a paragraph.\n\nAnother.")).toEqual([]);
  });

  it("excludes generated navigation, source, and bibliography headings", () => {
    const toc = extractMarkdownToc(
      [
        "# Title",
        "## Table of Contents",
        "1. [Introduction](#introduction)",
        "## Introduction",
        "## 1. Why It Matters",
        "### Key Points",
        "## References",
        "- **[s1]** A source",
        "## Sources",
        "### 2. Bibliography",
      ].join("\n"),
    );

    expect(toc).toEqual([
      { id: "introduction", title: "Introduction", level: 2 },
      { id: "1-why-it-matters", title: "1. Why It Matters", level: 2 },
      { id: "key-points", title: "Key Points", level: 3 },
    ]);
  });

  it("keeps ids aligned with the ids rehypeHeadingIds assigns", () => {
    const headings = [
      "Table of Contents",
      "1. Why It Matters",
      "References",
      "Key Points",
    ];
    const toc = extractMarkdownToc(headings.map((title) => `## ${title}`).join("\n"));
    const tree = {
      type: "root",
      children: headings.map((title) => ({
        type: "element",
        tagName: "h2",
        properties: {},
        children: [{ type: "text", value: title }],
      })),
    };

    rehypeHeadingIds()(tree);

    const renderedIds = tree.children.map(
      (node) => (node.properties as Record<string, unknown> | undefined)?.id,
    );
    expect(renderedIds).toEqual([
      "table-of-contents",
      "1-why-it-matters",
      "references",
      "key-points",
    ]);
    expect(toc.map((item) => item.id)).toEqual(["1-why-it-matters", "key-points"]);
    expect(toc.every((item) => renderedIds.includes(item.id))).toBe(true);
  });
});

describe("isSafeHttpUrl", () => {
  it("accepts only absolute http(s) URLs", () => {
    expect(isSafeHttpUrl("https://example.com/a")).toBe(true);
    expect(isSafeHttpUrl("http://example.com")).toBe(true);
    expect(isSafeHttpUrl("javascript:alert(1)")).toBe(false);
    expect(isSafeHttpUrl("data:text/html,hi")).toBe(false);
    expect(isSafeHttpUrl("/relative")).toBe(false);
    expect(isSafeHttpUrl("")).toBe(false);
    expect(isSafeHttpUrl(null)).toBe(false);
  });
});

describe("hastText", () => {
  it("collects nested text content", () => {
    expect(
      hastText({
        type: "element",
        children: [
          { type: "text", value: "Hello " },
          { type: "element", children: [{ type: "text", value: "world" }] },
        ],
      }),
    ).toBe("Hello world");
    expect(hastText({ type: "text", value: "solo" })).toBe("solo");
    expect(hastText(null)).toBe("");
  });
});

describe("formatBlogDuration", () => {
  it("formats sub-second, seconds, and minutes", () => {
    expect(formatBlogDuration(null)).toBe("");
    expect(formatBlogDuration(-5)).toBe("");
    expect(formatBlogDuration(Number.NaN)).toBe("");
    expect(formatBlogDuration(400)).toBe("<1s");
    expect(formatBlogDuration(1500)).toBe("2s");
    expect(formatBlogDuration(65_000)).toBe("1m 5s");
    expect(formatBlogDuration(120_000)).toBe("2m");
  });
});

describe("resolvePreviewMarkdown", () => {
  it("replaces media URIs with signed URLs and drops unresolved images", () => {
    const markdown = [
      "Intro",
      '![Chart](blog-media://abc "A chart")',
      "![Missing](blog-media://missing)",
      "![Unsafe](blog-media://unsafe)",
    ].join("\n\n");

    const resolved = resolvePreviewMarkdown(markdown, [
      { id: "abc", url: "https://cdn.example.com/chart.png" },
      { id: "unsafe", url: "javascript:alert(1)" },
    ]);

    expect(resolved).toContain('![Chart](https://cdn.example.com/chart.png "A chart")');
    expect(resolved).not.toContain("blog-media://");
    expect(resolved).not.toContain("Missing");
    expect(resolved).not.toContain("Unsafe");
  });

  it("resolves same-API media paths against the configured API origin", () => {
    const markdown = [
      '![Cover](blog-media://cover "Cover")',
      "![Inline](blog-media://inline)",
      "![Wrong](blog-media://wrong)",
      "![ProtocolRelative](blog-media://protocol-relative)",
    ].join("\n\n");

    const resolved = resolvePreviewMarkdown(
      markdown,
      [
        {
          id: "cover",
          url: "/api/v1/blog/media/11111111-1111-4111-8111-111111111111?token=one.two.three",
        },
        {
          id: "inline",
          url: "/api/v1/blog/media/22222222-2222-4222-8222-222222222222?token=four.five.six",
        },
        { id: "wrong", url: "/api/v1/exports/report.png?token=one.two.three" },
        {
          id: "protocol-relative",
          url: "//evil.example/api/v1/blog/media/33333333-3333-4333-8333-333333333333?token=abc",
        },
      ],
      "https://api.example.com/api/v1",
    );

    expect(resolved).toContain(
      '![Cover](https://api.example.com/api/v1/blog/media/11111111-1111-4111-8111-111111111111?token=one.two.three "Cover")',
    );
    expect(resolved).toContain(
      "![Inline](https://api.example.com/api/v1/blog/media/22222222-2222-4222-8222-222222222222?token=four.five.six)",
    );
    expect(resolved).not.toContain("Wrong");
    expect(resolved).not.toContain("ProtocolRelative");
    expect(resolved).not.toContain("blog-media://");
  });

  it("leaves ordinary remote images untouched", () => {
    const markdown = "![Remote](https://example.com/x.png)";
    expect(resolvePreviewMarkdown(markdown, [])).toBe(markdown);
  });
});

describe("rehypeHeadingIds", () => {
  it("adds deterministic ids to H2/H3 and dedupes", () => {
    const tree = {
      type: "root",
      children: [
        {
          type: "element",
          tagName: "h2",
          properties: {},
          children: [{ type: "text", value: "Hello World" }],
        },
        {
          type: "element",
          tagName: "h2",
          properties: {},
          children: [{ type: "text", value: "Hello World" }],
        },
        {
          type: "element",
          tagName: "h3",
          properties: {},
          children: [{ type: "text", value: "Café & Data" }],
        },
        {
          type: "element",
          tagName: "h4",
          properties: {},
          children: [{ type: "text", value: "Ignored" }],
        },
      ],
    };

    rehypeHeadingIds()(tree);

    const [first, second, third, fourth] = tree.children;
    expect(first.properties).toEqual({ id: "hello-world" });
    expect(second.properties).toEqual({ id: "hello-world-1" });
    expect(third.properties).toEqual({ id: "cafe-data" });
    expect(fourth.properties).toEqual({});
  });
});
