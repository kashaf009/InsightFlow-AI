import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");

const shell = read("./AuthPageShell.tsx");
const login = read("./LoginPage.tsx");
const signup = read("./SignupPage.tsx");
const reset = read("../../app/forgot-password/page.tsx");
const css = read("./auth-ui.css");
const layout = read("../../app/layout.tsx");

describe("auth Deep Current UI", () => {
  it("loads its own stylesheet instead of borrowing home component styles", () => {
    expect(layout).toContain('import "@/features/auth/auth-ui.css"');
    for (const source of [shell, login, signup, reset]) {
      expect(source).not.toContain("home-display");
    }
  });

  it("gives form pages the two-column brand panel", () => {
    expect(shell).toContain("showBrand?: boolean");
    expect(shell).toContain('className="auth-layout"');
    expect(shell).toContain('className="auth-brand"');
    for (const source of [login, signup, reset]) {
      expect(source).toContain("<AuthPageShell showBrand>");
    }
  });

  it("keeps status and unavailable pages focused", () => {
    expect(login.match(/<AuthPageShell showBrand>/g)).toHaveLength(1);
    expect(login.match(/<AuthPageShell>/g)).toHaveLength(2);
    expect(signup.match(/<AuthPageShell showBrand>/g)).toHaveLength(1);
    expect(signup.match(/<AuthPageShell>/g)).toHaveLength(2);
    expect(reset.match(/<AuthPageShell showBrand>/g)).toHaveLength(1);
    expect(shell.match(/<AuthPageShell>/g)).toHaveLength(1);
  });

  it("keeps the Deep Current materials and reduced-motion guard", () => {
    expect(css).toContain("background: var(--auth-abyss)");
    expect(css).toContain("backdrop-filter: blur(18px)");
    expect(css).toContain("outline: 2px solid var(--auth-glow)");
    expect(css).toContain("@media (prefers-reduced-motion: reduce)");
  });
});
