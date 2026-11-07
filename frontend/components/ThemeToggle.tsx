"use client";
import { useEffect, useState } from "react";

export default function ThemeToggle({
  className = "",
}: {
  className?: string;
}) {
  const [theme, setTheme] = useState<"dark" | "light">("dark");
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    // Đọc theme từ localStorage hoặc class hiện tại trên document
    const saved = localStorage.getItem("hr_theme") as "dark" | "light" | null;
    const initialTheme =
      saved || (document.documentElement.classList.contains("light") ? "light" : "dark");
    setTheme(initialTheme);
    applyTheme(initialTheme);
    setMounted(true);
  }, []);

  function applyTheme(newTheme: "dark" | "light") {
    if (newTheme === "light") {
      document.documentElement.classList.remove("dark");
      document.documentElement.classList.add("light");
      document.documentElement.style.colorScheme = "light";
    } else {
      document.documentElement.classList.remove("light");
      document.documentElement.classList.add("dark");
      document.documentElement.style.colorScheme = "dark";
    }
    localStorage.setItem("hr_theme", newTheme);
  }

  function toggle() {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    applyTheme(next);
  }

  if (!mounted) {
    return (
      <div
        className={`w-9 h-9 rounded-md border border-edge bg-panel flex items-center justify-center text-slate-500 opacity-60 ${className}`}
      >
        <span className="w-4 h-4" />
      </div>
    );
  }

  return (
    <button
      type="button"
      onClick={toggle}
      title={
        theme === "dark"
          ? "Chuyển sang giao diện Sáng (Light Theme)"
          : "Chuyển sang giao diện Tối (Dark Theme)"
      }
      aria-label={theme === "dark" ? "Chuyển sang giao diện Sáng" : "Chuyển sang giao diện Tối"}
      className={`w-9 h-9 rounded-md border border-edge bg-panel flex items-center justify-center text-slate-300 hover:text-white hover:bg-panelLight hover:border-edgeStrong transition-all duration-150 shadow-sm shrink-0 select-none ${className}`}
    >
      {theme === "dark" ? (
        /* Icon Mặt Trời khi đang ở Dark Mode (bấm để chuyển sang Light) */
        <svg
          className="w-4.5 h-4.5 text-amber-400 transition-transform duration-200 hover:rotate-45"
          fill="none"
          viewBox="0 0 24 24"
          stroke="currentColor"
        >
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth={2}
            d="M12 3v1m0 16v1m9-9h-1M4 12H3m15.364 6.364l-.707-.707M6.343 6.343l-.707-.707m12.728 0l-.707.707M6.343 17.657l-.707.707M16 12a4 4 0 11-8 0 4 4 0 018 0z"
          />
        </svg>
      ) : (
        /* Icon Mặt Trăng khi đang ở Light Mode (bấm để chuyển sang Dark) */
        <svg
          className="w-4.5 h-4.5 text-accent-light transition-transform duration-200 hover:-rotate-12"
          fill="none"
          viewBox="0 0 24 24"
          stroke="currentColor"
        >
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth={2}
            d="M20.354 15.354A9 9 0 018.646 3.646 9.003 9.003 0 0012 21a9.003 9.003 0 008.354-5.646z"
          />
        </svg>
      )}
    </button>
  );
}
