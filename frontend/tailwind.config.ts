import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/features/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        ink: "#142019",
        paper: "#f4f3ed",
        moss: "#47715b",
        mint: "#d9efdf",
        blog: {
          abyss: "#020a1a",
          deep: "#071733",
          ocean: "#0d2347",
          aqua: "#38bdf8",
          glow: "#7dd3fc",
          foam: "#eef7ff",
          mist: "#93aac8",
        },
      },
      fontFamily: {
        display: ["var(--font-display)", "Georgia", "serif"],
        sans: ["var(--font-sans)", "Arial", "sans-serif"],
      },
      boxShadow: {
        soft: "0 24px 70px rgba(20, 32, 25, 0.12)",
      },
    },
  },
  plugins: [],
};

export default config;
