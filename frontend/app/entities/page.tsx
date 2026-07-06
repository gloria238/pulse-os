"use client";

import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import PageHeader from "@/components/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Button } from "@/components/ui/button";
import { ChevronRight } from "lucide-react";

interface Entity {
  id: string;
  type: string;
  name: string;
  aliases: string[];
  updated_at: string;
}

const TYPES = ["", "person", "company", "project", "topic", "technology"];
const TYPE_LABELS: Record<string, string> = {
  "": "全部类型",
  person: "个人",
  company: "公司",
  project: "项目",
  topic: "话题",
  technology: "技术",
};

const STATUS_LABELS: Record<string, string> = {
  fresh: "最新",
  stale: "待更新",
  rebuilding: "重建中",
  building: "构建中",
  archived: "已归档",
  unknown: "未知",
  error: "错误",
};

const STATUS_STYLES: Record<string, string> = {
  fresh: "bg-emerald-50 text-emerald-600 border-emerald-200",
  stale: "bg-amber-50 text-amber-600 border-amber-200",
  rebuilding: "bg-blue-50 text-blue-600 border-blue-200",
  building: "bg-purple-50 text-purple-600 border-purple-200",
  archived: "bg-zinc-100 text-zinc-400 border-zinc-200",
};

export default function EntitiesPage() {
  const [entities, setEntities] = useState<Entity[]>([]);
  const [contextStatuses, setContextStatuses] = useState<Record<string, string>>({});
  const [typeFilter, setTypeFilter] = useState("");
  const [loading, setLoading] = useState(true);

  const fetchEntities = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.getEntities(undefined, typeFilter || undefined);
      const list = Array.isArray(data) ? data : [];
      setEntities(list);

      const statuses: Record<string, string> = {};
      await Promise.all(
        list.map(async (e: Entity) => {
          try {
            const cd = await api.getContext(e.id);
            statuses[e.id] = cd.status || "unknown";
          } catch {
            statuses[e.id] = "error";
          }
        })
      );
      setContextStatuses(statuses);
    } catch {
      // 后端可能未启动
    }
    setLoading(false);
  }, [typeFilter]);

  useEffect(() => {
    fetchEntities();
  }, [fetchEntities]);

  return (
    <div>
      <PageHeader
        title="实体"
        description="被追踪的实体及其上下文状态"
        action={
          <div className="flex gap-2">
            {TYPES.map((t) => (
              <Button
                key={t}
                variant={typeFilter === t ? "secondary" : "ghost"}
                size="sm"
                onClick={() => setTypeFilter(t)}
              >
                {TYPE_LABELS[t]}
              </Button>
            ))}
          </div>
        }
      />

      <div className="p-8">
        {loading ? (
          <div className="space-y-3">
            {[1, 2, 3].map((i) => (
              <Card key={i}>
                <CardContent className="p-4">
                  <Skeleton className="h-5 w-48" />
                </CardContent>
              </Card>
            ))}
          </div>
        ) : entities.length === 0 ? (
          <Card>
            <CardContent className="p-12 text-center">
              <p className="text-zinc-500">暂无实体。</p>
              <p className="text-sm text-zinc-400 mt-1">
                通过 Webhook API 推送事件即可自动创建实体。
              </p>
            </CardContent>
          </Card>
        ) : (
          <div className="grid gap-3">
            {entities.map((e) => (
              <Link key={e.id} href={`/entities/${e.id}`}>
                <Card className="hover:shadow-md transition-shadow cursor-pointer">
                  <CardContent className="p-4 flex items-center justify-between">
                    <div className="flex items-center gap-3">
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-zinc-900">{e.name}</span>
                          <Badge variant="secondary" className="text-xs">
                            {TYPE_LABELS[e.type] || e.type}
                          </Badge>
                        </div>
                        {e.aliases?.length > 0 && (
                          <p className="text-xs text-zinc-400 mt-0.5">
                            {e.aliases.join(", ")}
                          </p>
                        )}
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      {contextStatuses[e.id] && (
                        <Badge
                          variant="outline"
                          className={STATUS_STYLES[contextStatuses[e.id]] || "bg-zinc-100"}
                        >
                          {STATUS_LABELS[contextStatuses[e.id]] || contextStatuses[e.id]}
                        </Badge>
                      )}
                      <ChevronRight className="w-4 h-4 text-zinc-300" />
                    </div>
                  </CardContent>
                </Card>
              </Link>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
