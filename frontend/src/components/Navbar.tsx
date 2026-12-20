"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { ShieldCheck } from "lucide-react";

export function Navbar() {
  const pathname = usePathname();
  const isDetail = pathname?.startsWith("/investigations/");

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur-sm">
      <div className="mx-auto flex h-12 max-w-7xl items-center justify-between px-4 sm:px-6">
        <div className="flex items-center gap-3">
          <Link href="/" className="flex items-center gap-2 text-slate-900 hover:opacity-80 transition-opacity">
            <ShieldCheck className="h-4 w-4 text-slate-900" />
            <span className="text-sm font-semibold tracking-tight">OpenCorp Intel</span>
          </Link>
          <span className="hidden sm:inline text-xs text-slate-300">/</span>
          <span className="hidden sm:inline text-xs text-slate-500">
            UK Corporate Due Diligence
          </span>
        </div>

        <nav className="flex items-center gap-1 text-xs font-medium">
          <Link
            href="/"
            className={`rounded-md px-2.5 py-1 transition-colors ${
              !isDetail
                ? "bg-slate-100 text-slate-900"
                : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
            }`}
          >
            Dashboard
          </Link>
        </nav>
      </div>
    </header>
  );
}
