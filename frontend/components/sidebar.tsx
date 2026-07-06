"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";
import { Building2, ListTodo, BarChart3, Search, Zap } from "lucide-react";

const navItems = [
  { href: "/entities", label: "实体", icon: Building2 },
  { href: "/plans", label: "计划", icon: ListTodo },
  { href: "/analytics", label: "分析", icon: BarChart3 },
  { href: "/search", label: "搜索", icon: Search },
];

export default function Sidebar() {
  const pathname = usePathname();
  const isActive = (href: string) =>
    pathname === href || pathname.startsWith(href + "/");

  return (
    <aside className="w-[220px] flex-shrink-0 bg-white border-r border-zinc-200 flex flex-col h-screen">
      {/* Logo */}
      <div className="px-5 py-5 border-b border-zinc-100">
        <div className="flex items-center gap-2">
          <Zap className="w-5 h-5 text-zinc-900" />
          <span className="font-semibold text-zinc-900 text-base">Pulse OS</span>
        </div>
        <p className="text-xs text-zinc-400 mt-0.5">信息上下文引擎</p>
      </div>

      {/* Navigation */}
      <nav className="flex-1 px-3 py-4 space-y-1">
        {navItems.map((item) => {
          const Icon = item.icon;
          return (
            <Link
              key={item.href}
              href={item.href}
              className={cn(
                "flex items-center gap-3 px-3 py-2 rounded-md text-sm transition-colors",
                isActive(item.href)
                  ? "bg-zinc-100 text-zinc-900 font-medium"
                  : "text-zinc-500 hover:text-zinc-900 hover:bg-zinc-50"
              )}
            >
              <Icon className="w-4 h-4" />
              {item.label}
            </Link>
          );
        })}
      </nav>

      {/* Footer */}
      <div className="px-5 py-3 border-t border-zinc-100">
        <span className="text-xs text-zinc-400">v0.2</span>
      </div>
    </aside>
  );
}
