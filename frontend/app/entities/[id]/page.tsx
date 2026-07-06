"use client";

import { useEffect, useState, useCallback } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import PageHeader from "@/components/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Separator } from "@/components/ui/separator";
import { RefreshCw, ThumbsUp, ThumbsDown, Clock } from "lucide-react";

interface TimelineEntry {
  date: string;
  event_type: string;
  description: string;
}

interface ContextData {
  status: string;
  context: {
    id: string;
    summary: string;
    timeline: TimelineEntry[];
    key_entities: any[];
    version: number;
    generated_at: string;
    status: string;
  } | null;
  eta_seconds: number | null;
}

const STATUS_LABELS: Record<string, string> = {
  fresh: "最新",
  stale: "待更新",
  rebuilding: "重建中",
  building: "构建中",
};

const STATUS_BADGE: Record<string, string> = {
  fresh: "bg-emerald-50 text-emerald-600 border-emerald-200",
  stale: "bg-amber-50 text-amber-600 border-amber-200",
  rebuilding: "bg-blue-50 text-blue-600 border-blue-200",
  building: "bg-purple-50 text-purple-600 border-purple-200",
};

const TYPE_LABELS: Record<string, string> = {
  person: "个人",
  company: "公司",
  project: "项目",
  topic: "话题",
  technology: "技术",
};

export default function EntityDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [entity, setEntity] = useState<any>(null);
  const [context, setContext] = useState<ContextData | null>(null);
  const [polling, setPolling] = useState(false);
  const [loading, setLoading] = useState(true);
  const [outcomeSent, setOutcomeSent] = useState(false);

  const fetchContext = useCallback(async () => {
    if (!id) return;
    try {
      const data = await api.getContext(id);
      setContext(data);
      if (data.status === "building" || data.status === "rebuilding") {
        setPolling(true);
      } else {
        setPolling(false);
      }
    } catch {
      // 后端可能未启动
    }
  }, [id]);

  useEffect(() => {
    if (!id) return;
    (async () => {
      setLoading(true);
      try {
        const [entData] = await Promise.all([api.getEntity(id), fetchContext()]);
        setEntity(entData);
      } catch {
        // 后端可能未启动
      }
      setLoading(false);
    })();
  }, [id, fetchContext]);

  useEffect(() => {
    if (!polling) return;
    const interval = setInterval(fetchContext, 5000);
    return () => clearInterval(interval);
  }, [polling, fetchContext]);

  const handleRebuild = async () => {
    try {
      await api.rebuildContext(id!);
      setPolling(true);
      fetchContext();
    } catch {
      // ignore
    }
  };

  const submitOutcome = async (signal: "positive" | "negative" | "neutral") => {
    if (!context?.context?.id) return;
    try {
      await api.submitOutcome(context.context.id, context.context.version, signal);
      setOutcomeSent(true);
      setTimeout(() => setOutcomeSent(false), 2000);
    } catch {
      // ignore
    }
  };

  if (loading) {
    return (
      <div>
        <div className="border-b border-zinc-200 bg-white px-8 py-6">
          <Skeleton className="h-6 w-48" />
        </div>
        <div className="p-8 space-y-4">
          <Skeleton className="h-32 w-full" />
          <Skeleton className="h-64 w-full" />
        </div>
      </div>
    );
  }

  if (!entity || entity.detail) {
    return (
      <div>
        <PageHeader title="未找到" />
        <div className="p-8">
          <Card>
            <CardContent className="p-12 text-center text-zinc-500">实体不存在。</CardContent>
          </Card>
        </div>
      </div>
    );
  }

  return (
    <div>
      <PageHeader
        title={entity.name}
        description={`${TYPE_LABELS[entity.type] || entity.type} · 创建于 ${new Date(entity.created_at).toLocaleDateString("zh-CN")}`}
      />

      <div className="p-8 space-y-6">
        {/* Entity info */}
        <Card>
          <CardContent className="p-6">
            <div className="flex items-center gap-2 mb-3">
              <Badge variant="secondary">{TYPE_LABELS[entity.type] || entity.type}</Badge>
              {entity.aliases?.map((a: string) => (
                <Badge key={a} variant="outline" className="text-xs">
                  {a}
                </Badge>
              ))}
            </div>
          </CardContent>
        </Card>

        {/* Context section */}
        <Card>
          <CardContent className="p-6">
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-2">
                <h2 className="text-lg font-semibold text-zinc-900">上下文</h2>
                {context?.status && (
                  <Badge variant="outline" className={STATUS_BADGE[context.status] || "bg-zinc-100"}>
                    {STATUS_LABELS[context.status] || context.status}
                  </Badge>
                )}
              </div>
              <Button variant="outline" size="sm" onClick={handleRebuild}>
                <RefreshCw className="w-3 h-3 mr-1" />
                重建
              </Button>
            </div>

            {context?.status === "building" ? (
              <div className="py-8 text-center text-zinc-400">
                <RefreshCw className="w-5 h-5 animate-spin mx-auto mb-2" />
                正在构建上下文…（预计 {context.eta_seconds || 30} 秒）
              </div>
            ) : context?.status === "rebuilding" ? (
              <div className="py-8 text-center text-zinc-400">
                <RefreshCw className="w-5 h-5 animate-spin mx-auto mb-2" />
                正在重建…
              </div>
            ) : context?.context?.summary ? (
              <div>
                <p className="text-zinc-700 leading-relaxed">{context.context.summary}</p>

                {/* Timeline */}
                {context.context.timeline?.length > 0 && (
                  <div className="mt-6">
                    <h3 className="text-sm font-semibold text-zinc-500 mb-3">时间线</h3>
                    <div className="space-y-2">
                      {context.context.timeline.slice(0, 10).map((t, i) => (
                        <div key={i} className="flex gap-3 text-sm border-l-2 border-zinc-200 pl-3 py-1">
                          <span className="text-zinc-400 w-24 shrink-0 text-xs">{t.date?.slice(0, 10)}</span>
                          <span className="text-zinc-500 font-mono text-xs w-36 shrink-0">{t.event_type}</span>
                          <span className="text-zinc-600">{t.description}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Key entities */}
                {context.context.key_entities?.length > 0 && (
                  <div className="mt-4">
                    <h3 className="text-sm font-semibold text-zinc-500 mb-2">关联实体</h3>
                    <div className="flex gap-2 flex-wrap">
                      {context.context.key_entities.map((ke: any, i: number) => (
                        <Badge key={i} variant="secondary">
                          {typeof ke === "string" ? ke : ke.name || JSON.stringify(ke)}
                        </Badge>
                      ))}
                    </div>
                  </div>
                )}

                <Separator className="my-6" />

                {/* Outcome signal buttons */}
                <div className="flex items-center gap-2">
                  <span className="text-xs text-zinc-400 mr-1">反馈：</span>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => submitOutcome("positive")}
                    className="text-emerald-600 hover:text-emerald-700 hover:bg-emerald-50"
                  >
                    <ThumbsUp className="w-3 h-3 mr-1" /> 信息准确
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => submitOutcome("negative")}
                    className="text-red-600 hover:text-red-700 hover:bg-red-50"
                  >
                    <ThumbsDown className="w-3 h-3 mr-1" /> 信息有误
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => submitOutcome("neutral")}
                    className="text-zinc-500"
                  >
                    <Clock className="w-3 h-3 mr-1" /> 信息过时
                  </Button>
                  {outcomeSent && (
                    <span className="text-xs text-emerald-600 ml-1">已提交 ✓</span>
                  )}
                </div>
              </div>
            ) : (
              <div className="py-8 text-center text-zinc-400">
                暂无上下文数据。推送事件后将自动生成上下文。
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
