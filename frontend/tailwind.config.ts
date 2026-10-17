import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#0f1117",        // nền chính
        panel: "#171a21",      // panel / sidebar
        edge: "#242a35",       // border mảnh
        accent: "#ff6a3d",     // cam nút/agent (theo mockup)
        cyan: "#22d3ee",       // xanh candidate secondary
        danger: "#ef4444",
      },
      fontFamily: { sans: ["Inter", "system-ui", "sans-serif"] },
    },
  },
  plugins: [],
};
export default config;
