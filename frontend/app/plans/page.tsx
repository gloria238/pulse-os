"use client";

import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import PageHeader from "@/components/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Progress } from "@/components/ui/progress";
import { Plus } from "lucide-react";

const STATUS_LABELS: Record<string, string> = {
  generating: "生成中",
  draft: "草稿",
  active: "执行中",
  completed: "已完成",
  abandoned: "已放弃",
  waiting_context: "等待上下文",
};

const STATUS_STYLES: Record<string, string> = {
  generating: "bg-purple-50 text-purple-600 border-purple-200",
  draft: "bg-blue-50 text-blue-600 border-blue-200",
  active: "bg-emerald-50 text-emerald-600 border-emerald-200",
  completed: "bg-zinc-100 text-zinc-500 border-zinc-200",
  abandoned: "bg-red-50 text-red-500 border-red-200",
  waiting_context: "bg-amber-50 text-amber-600 border-amber-200",
};

interface PlanSummary {
  id: string;
  anchor_entity_id: string;
  goal: string;
  status: string;
  generated_at: string;
  task_count: number;
  tasks_done: number;
}

export default function PlansPage() {
  const [plans, setPlans] = useState<PlanSummary[]>([]);
  const [loading, setLoading] = useState(true);

  const fetchPlans = useCallback(async () => {
    try {
      const data = await api.getPlans();
      setPlans(Array.isArray(data) ? data : []);
    } catch {
      // 后端可能未启动
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    fetchPlans();
  }, [fetchPlans]);

  return (
    <div>
      <PageHeader
        title="计划"
        description="基于上下文生成的执行计划"
        action={
          <Button size="sm" asChild>
            <Link href="/entities">
              <Plus className="w-4 h-4 mr-1" />
              新建计划
            </Link>
          </Button>
        }
      />

      <div className="p-8">
        {loading ? (
          <div className="space-y-3">
            {[1, 2, 3].map((i) => (
              <Card key={i}>
                <CardContent className="p-4">
                  <Skeleton className="h-5 w-64 mb-2" />
                  <Skeleton className="h-3 w-32" />
                </CardContent>
              </Card>
            ))}
          </div>
        ) : plans.length === 0 ? (
          <Card>
            <CardContent className="p-12 text-center">
              <p className="text-zinc-500">暂无计划。</p>
              <p className="text-sm text-zinc-400 mt-1">
                在实体详情页点击"生成计划"即可创建。
              </p>
            </CardContent>
          </Card>
        ) : (
          <div className="grid gap-3">
            {plans.map((p) => {
              const progress = p.task_count > 0 ? Math.round((p.tasks_done / p.task_count) * 100) : 0;
              return (
                <Link key={p.id} href={`/plans/${p.id}`}>
                  <Card className="hover:shadow-md transition-shadow cursor-pointer">
                    <CardContent className="p-4">
                      <div className="flex items-start justify-between mb-2">
                        <div className="flex-1 mr-4">
                          <p className="font-medium text-zinc-900 line-clamp-1">{p.goal}</p>
                          <p className="text-xs text-zinc-400 mt-0.5">
                            {new Date(p.generated_at).toLocaleDateString("zh-CN")}
                          </p>
                        </div>
                        <Badge variant="outline" className={STATUS_STYLES[p.status] || "bg-zinc-100"}>
                          {STATUS_LABELS[p.status] || p.status}
                        </Badge>
                      </div>
                      {p.task_count > 0 && (
                        <div className="flex items-center gap-2 mt-2">
                          <Progress value={progress} className="h-1.5 flex-1" />
                          <span className="text-xs text-zinc-400 whitespace-nowrap">
                            {p.tasks_done}/{p.task_count} 任务
                          </span>
                        </div>
                      )}
                    </CardContent>
                  </Card>
                </Link>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
