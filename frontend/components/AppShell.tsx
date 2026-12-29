"use client";
import { createContext, useContext, useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import DemoBar from "@/components/DemoBar";
import Sidebar from "@/components/Sidebar";
import { getMe } from "@/lib/api";
import type { User } from "@/lib/types";

const UserContext = createContext<User | null>(null);
export const useUser = () => useContext(UserContext);

export const ADMIN_PAGES = ["/users", "/settings", "/status", "/test"];

/** Khung trang của HR: cần đăng nhập. Trang đăng nhập và phòng của ứng viên đứng riêng.
 *  Đây chỉ là phần hiển thị; quyền thật do backend kiểm tra ở mọi request. */
export default function AppShell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const open = path === "/login" || path.startsWith("/phong-van/");
  const [user, setUser] = useState<User | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    // Lỗi 401 đã được api.ts chuyển sang trang đăng nhập.
    if (!open && !user) {
      getMe().then(setUser).catch((e) => { if (e.status !== 401) setError(e.message); });
    }
  }, [open, user]);

  if (open) return <Page><main className="min-h-0 flex-1 overflow-y-auto w-full">{children}</main></Page>;
  if (!user) {
    return (
      <Page>
        <main className="flex-1 flex items-center justify-center text-sm text-slate-400" role="status">
          {error ? `Không kết nối được máy chủ (${error}). Hãy tải lại trang.` : "Đang kiểm tra đăng nhập…"}
        </main>
      </Page>
    );
  }
  const denied = user.role !== "admin" && ADMIN_PAGES.some((p) => path.startsWith(p));
  return (
    <UserContext.Provider value={user}>
      <Page role={user.role}>
        <Sidebar />
        <main className="min-h-0 flex-1 overflow-y-auto w-full">
          {denied ? <p className="p-8 text-sm text-slate-300">Trang này chỉ dành cho quản trị viên.</p> : children}
        </main>
      </Page>
    </UserContext.Provider>
  );
}

function Page({ role, children }: { role?: User["role"]; children: React.ReactNode }) {
  return (
    <div className="flex flex-col w-full h-full">
      <DemoBar role={role} />
      <div className="flex flex-1 min-h-0 flex-col md:flex-row">{children}</div>
    </div>
  );
}
