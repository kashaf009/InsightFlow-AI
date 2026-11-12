import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

/**
 * Regression guard for the chat composer hover bug.
 *
 * `ws-btn3d` used to rotate in 3D on hover. Because the composer was a
 * `preserve-3d` container with its own background, the rotated button spent
 * half of its plane behind that background and was occluded — hovering Send
 * or Upload made most of the button disappear. Keep the button flat and the
 * composer out of a 3D rendering context.
 */
const css = readFileSync(new URL("../../app/globals.css", import.meta.url), "utf8");

function rule(selector: string): string {
  const start = css.indexOf(`${selector} {`);
  expect(start, `missing ${selector} rule`).toBeGreaterThan(-1);
  const end = css.indexOf("}", start);
  return css.slice(start, end + 1);
}

describe("workspace button hover", () => {
  it("keeps ws-btn3d flat so it cannot sink behind a parent plane", () => {
    const base = rule(".ws-btn3d");
    expect(base).not.toContain("preserve-3d");
    expect(base).not.toContain("rotate");
  });

  it("does not turn the chat composer into a 3D rendering context", () => {
    expect(rule(".ws-composer")).not.toContain("preserve-3d");
  });

  it("lifts the hover state in 2D and sweeps light in the background", () => {
    const hover = rule(".ws-btn3d:hover:not(:disabled)");
    expect(hover).toContain("translateY(-2px)");
    expect(hover).toContain("ws-btn-sheen");
    expect(hover).not.toContain("rotate");
  });
});
