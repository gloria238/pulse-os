"use client";

import { useEffect, useState, useCallback } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import PageHeader from "@/components/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { Play, XCircle, CheckCircle2, Loader2, ArrowRight } from "lucide-react";

const TASK_LABELS: Record<string, string> = {
  pending: "待开始",
  in_progress: "进行中",
  done: "已完成",
  skipped: "已跳过",
  failed: "失败",
};

const TASK_STATUS: Record<string, string> = {
  pending: "bg-zinc-100 text-zinc-500",
  in_progress: "bg-blue-50 text-blue-600",
  done: "bg-emerald-50 text-emerald-600",
  skipped: "bg-amber-50 text-amber-600",
  failed: "bg-red-50 text-red-600",
};

const PLAN_LABELS: Record<string, string> = {
  generating: "生成中",
  draft: "草稿",
  active: "执行中",
  completed: "已完成",
  abandoned: "已放弃",
};

const PLAN_STATUS: Record<string, string> = {
  generating: "bg-purple-50 text-purple-600",
  draft: "bg-blue-50 text-blue-600",
  active: "bg-emerald-50 text-emerald-600",
  completed: "bg-zinc-100 text-zinc-500",
  abandoned: "bg-red-50 text-red-500",
};

export default function PlanDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [plan, setPlan] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [polling, setPolling] = useState(false);
  const [updating, setUpdating] = useState<string | null>(null);

  const fetchPlan = useCallback(async () => {
    if (!id) return;
    try {
      const data = await api.getPlan(id);
      setPlan(data);
      if (data.status === "generating") {
        setPolling(true);
      } else {
        setPolling(false);
      }
    } catch {
      // ignore
    }
    setLoading(false);
  }, [id]);

  useEffect(() => {
    fetchPlan();
  }, [fetchPlan]);

  useEffect(() => {
    if (!polling) return;
    const interval = setInterval(fetchPlan, 3000);
    return () => clearInterval(interval);
  }, [polling, fetchPlan]);

  async function handleTaskStatus(taskId: string, status: string) {
    setUpdating(taskId);
    try {
      await api.updateTaskStatus(taskId, status);
      await fetchPlan();
    } catch {
      // ignore
    }
    setUpdating(null);
  }

  async function handleActivate() {
    try {
      await api.activatePlan(id!);
      await fetchPlan();
    } catch {
      // ignore
    }
  }

  async function handleAbandon() {
    try {
      await api.abandonPlan(id!);
      await fetchPlan();
    } catch {
      // ignore
    }
  }

  if (loading) {
    return (
      <div>
        <div className="border-b border-zinc-200 bg-white px-8 py-6">
          <Skeleton className="h-6 w-64" />
          <Skeleton className="h-4 w-48 mt-2" />
        </div>
        <div className="p-8 space-y-4">
          {[1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-20 w-full" />
          ))}
        </div>
      </div>
    );
  }

  if (!plan) {
    return (
      <div>
        <PageHeader title="未找到" />
        <div className="p-8">
          <Card>
            <CardContent className="p-12 text-center text-zinc-500">计划不存在。</CardContent>
          </Card>
        </div>
      </div>
    );
  }

  const tasks = plan.tasks || [];
  const doneCount = tasks.filter((t: any) => t.status === "done").length;
  const progressPct = tasks.length > 0 ? Math.round((doneCount / tasks.length) * 100) : 0;

  return (
    <div>
      <PageHeader
        title={plan.goal}
        description={`置信度：${plan.overall_confidence ? (plan.overall_confidence * 100).toFixed(0) + "%" : "—"} · 生成时间：${new Date(plan.generated_at).toLocaleDateString("zh-CN")}`}
        action={
          <div className="flex gap-2">
            {plan.status === "draft" && (
              <Button size="sm" onClick={handleActivate}>
                <Play className="w-3 h-3 mr-1" /> 启动执行
              </Button>
            )}
            {(plan.status === "draft" || plan.status === "active") && (
              <Button size="sm" variant="ghost" onClick={handleAbandon}>
                <XCircle className="w-3 h-3 mr-1" /> 放弃
              </Button>
            )}
          </div>
        }
      />

      <div className="p-8 space-y-6">
        {/* Progress */}
        {tasks.length > 0 && (
          <Card>
            <CardContent className="p-4">
              <div className="flex items-center gap-3">
                <Badge className={PLAN_STATUS[plan.status] || "bg-zinc-100"}>
                  {PLAN_LABELS[plan.status] || plan.status}
                </Badge>
                <Progress value={progressPct} className="flex-1 h-2" />
                <span className="text-sm text-zinc-400">
                  {doneCount}/{tasks.length} 任务
                </span>
              </div>
            </CardContent>
          </Card>
        )}

        {/* Generating state */}
        {plan.status === "generating" && (
          <Card>
            <CardContent className="p-12 text-center">
              <Loader2 className="w-6 h-6 animate-spin mx-auto mb-3 text-zinc-400" />
              <p className="text-zinc-500">LangGraph 正在生成执行计划…</p>
              <p className="text-xs text-zinc-400 mt-1">预计 {plan.estimated_seconds || "45"} 秒</p>
            </CardContent>
          </Card>
        )}

        {/* Sub-goals */}
        {plan.sub_goals?.length > 0 && (
          <Card>
            <CardContent className="p-6">
              <h3 className="text-sm font-semibold text-zinc-500 mb-3">子目标</h3>
              <div className="space-y-2">
                {plan.sub_goals.map((sg: any, i: number) => (
                  <div key={i} className="flex items-center gap-3 text-sm">
                    <Badge variant="secondary" className="shrink-0">
                      {sg.priority_weight != null ? `${(sg.priority_weight * 100).toFixed(0)}%` : "—"}
                    </Badge>
                    <span className="text-zinc-700">{sg.description}</span>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        )}

        {/* Tasks */}
        {tasks.length > 0 && (
          <Card>
            <CardContent className="p-6">
              <h3 className="text-sm font-semibold text-zinc-500 mb-4">任务列表</h3>
              <div className="space-y-3">
                {tasks.map((t: any) => (
                  <div
                    key={t.id}
                    className="flex items-start justify-between py-3 border-b border-zinc-100 last:border-0"
                  >
                    <div className="flex-1 mr-4">
                      <div className="flex items-center gap-2">
                        <span className="text-xs text-zinc-400 w-6">{t.step_order}</span>
                        <span className="font-medium text-zinc-900 text-sm">{t.title}</span>
                        <Badge className={TASK_STATUS[t.status] || "bg-zinc-100"}>
                          {TASK_LABELS[t.status] || t.status}
                        </Badge>
                      </div>
                      {t.description && (
                        <p className="text-xs text-zinc-400 mt-1 ml-8">{t.description}</p>
                      )}
                      <div className="flex items-center gap-3 mt-1 ml-8">
                        {t.estimated_effort && (
                          <span className="text-xs text-zinc-400">{t.estimated_effort}</span>
                        )}
                        {t.assigned_processor && (
                          <span className="text-xs text-zinc-400">{t.assigned_processor}</span>
                        )}
                        <span className="text-xs text-zinc-300">
                          优先级 {t.priority_score} 置信度 {t.confidence_score}
                        </span>
                      </div>
                    </div>

                    {/* Action buttons */}
                    <div className="flex items-center gap-1 shrink-0">
                      {t.status === "pending" && (
                        <Button
                          size="sm"
                          variant="ghost"
                          disabled={updating === t.id}
                          onClick={() => handleTaskStatus(t.id, "in_progress")}
                        >
                          <Play className="w-3 h-3" />
                        </Button>
                      )}
                      {t.status === "in_progress" && (
                        <Button
                          size="sm"
                          variant="ghost"
                          className="text-emerald-600"
                          disabled={updating === t.id}
                          onClick={() => handleTaskStatus(t.id, "done")}
                        >
                          <CheckCircle2 className="w-3 h-3" />
                        </Button>
                      )}
                      {(t.status === "pending" || t.status === "in_progress") && (
                        <Button
                          size="sm"
                          variant="ghost"
                          className="text-zinc-400"
                          disabled={updating === t.id}
                          onClick={() => handleTaskStatus(t.id, "skipped")}
                        >
                          <ArrowRight className="w-3 h-3" />
                        </Button>
                      )}
                      {updating === t.id && (
                        <Loader2 className="w-4 h-4 animate-spin text-zinc-400" />
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}
