import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "var(--color-ink)",
        panel: "var(--color-panel)",
        panelLight: "var(--color-panel-light)",
        edge: "var(--color-edge)",
        edgeStrong: "var(--color-edge-strong)",
        accent: {
          DEFAULT: "#4f46e5",   // Iris / Intelligence Blue
          hover: "#4338ca",
          light: "#6366f1",
          muted: "rgba(99, 102, 241, 0.12)",
        },
        teal: {
          DEFAULT: "#0d9488",   // Verified / Matched Skills
          light: "#14b8a6",
          muted: "rgba(20, 184, 166, 0.12)",
        },
        danger: {
          DEFAULT: "#e11d48",   // Carmine / Security Alert
          light: "#f43f5e",
          muted: "rgba(225, 29, 72, 0.12)",
        },
        amber: {
          DEFAULT: "#d97706",   // HR Override / Caution
          light: "#f59e0b",
          muted: "rgba(245, 158, 11, 0.12)",
        },
      },
      fontFamily: {
        sans: [
          "-apple-system",
          "BlinkMacSystemFont",
          '"Segoe UI"',
          "Roboto",
          '"Helvetica Neue"',
          "Arial",
          "sans-serif",
        ],
        mono: [
          '"JetBrains Mono"',
          '"Fira Code"',
          "ui-monospace",
          "SFMono-Regular",
          "Menlo",
          "Monaco",
          "Consolas",
          "monospace",
        ],
      },
    },
  },
  plugins: [],
};
export default config;
