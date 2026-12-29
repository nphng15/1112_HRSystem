import type { Config } from "tailwindcss";

const v = (name: string) => `rgb(var(--${name}) / <alpha-value>)`;

const config: Config = {
  darkMode: "class",
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  theme: {
    extend: {
      // Mọi màu lấy từ biến trong globals.css, nên nền sáng và tối dùng chung class.
      colors: {
        ink: v("page"),
        panel: v("panel"),
        panelLight: v("subtle"),
        edge: v("edge"),
        edgeStrong: v("edge-strong"),
        strong: v("strong"),
        side: v("side"),
        slate: { 100: v("text"), 200: v("text"), 300: v("text-2"), 400: v("muted"), 500: v("muted"), 600: v("edge-strong") },
        accent: { DEFAULT: v("accent"), hover: v("accent-hover"), light: v("accent-text"), muted: "rgb(var(--accent) / 0.1)" },
        teal: { DEFAULT: v("good"), light: v("good-text"), muted: "rgb(var(--good) / 0.1)" },
        danger: { DEFAULT: v("bad"), light: v("bad-text"), muted: "rgb(var(--bad) / 0.09)" },
        amber: { DEFAULT: v("warm"), light: v("warm-text"), muted: "rgb(var(--warm) / 0.12)" },
      },
      fontSize: { xs: ["0.8125rem", "1.25rem"], sm: ["0.875rem", "1.375rem"] },
      fontFamily: {
        sans: ['"Be Vietnam Pro"', "system-ui", "sans-serif"],
        mono: ["ui-monospace", "SFMono-Regular", "Menlo", "Consolas", "monospace"],
      },
    },
  },
  plugins: [],
};
export default config;