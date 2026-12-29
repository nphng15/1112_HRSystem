import type { Metadata } from "next";

// Mã phỏng vấn nằm trong đường dẫn: không gửi nó sang trang khác, không cho công cụ tìm kiếm lưu.
export const metadata: Metadata = { title: "Phỏng vấn", referrer: "no-referrer", robots: "noindex" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}