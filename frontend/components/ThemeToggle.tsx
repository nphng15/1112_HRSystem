"use client";
import { useEffect, useState } from "react";

export default function ThemeToggle({ className = "" }: { className?: string }) {
  const [dark, setDark] = useState(false);
  // layout.tsx đã đặt class trước khi trang vẽ; ở đây chỉ đọc lại.
  useEffect(() => { setDark(document.documentElement.classList.contains("dark")); }, []);

  function toggle() {
    document.documentElement.classList.toggle("dark", !dark);
    localStorage.setItem("hr_theme", dark ? "light" : "dark");
    setDark(!dark);
  }

  return <button type="button" onClick={toggle} className={className}>{dark ? "Dùng nền sáng" : "Dùng nền tối"}</button>;
}
