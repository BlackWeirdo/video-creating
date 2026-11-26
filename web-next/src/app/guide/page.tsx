"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import {
  BookOpen,
  Clapperboard,
  Compass,
  HelpCircle,
  LifeBuoy,
  Rocket,
  Search,
  ShieldCheck,
  Sparkles,
  Workflow,
  X,
} from "lucide-react";
import { useWorkspace } from "@/lib/api";
import {
  ADVANCED_TOPIC_GUIDES,
  ALL_PAGE_GUIDES,
  ContentPolicy,
  CPU_MODEL_GUIDES,
  FALLBACK_BADGE_GUIDES,
  GLOSSARY_ITEMS,
  GuideClusterId,
  POLICY_PLAIN_LABELS,
  searchGuideContent,
  STUDIO_PAGE_GUIDES,
  TELEGRAM_COMMANDS,
  TROUBLESHOOTING_ITEMS,
  WORKFLOW_GUIDES,
} from "@/lib/guide";
import { PageGuideCard } from "@/app/guide/_components/PageGuideCard";
import { WorkflowsSection } from "@/app/guide/_components/WorkflowsSection";
import {
  AdvancedGuideSection,
  GlossaryAndFallbacksSection,
} from "@/app/guide/_components/ReferenceAndAdvancedSections";
import { GettingStartedRoadmap } from "@/components/vc/GettingStartedRoadmap";
import { PageHeader } from "@/components/vc/PageHeader";
import { PolicyBadge } from "@/components/vc/PolicyBadge";
import { Card, SectionHeading } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { TabPanel, TabsBar, TabsRoot, TabTrigger } from "@/components/ui/overlays";

const CLUSTER_FILTERS: { id: "all" | GuideClusterId; label: string }[] = [
  { id: "all", label: "Tất cả (23 trang)" },
  { id: "setup", label: "Thiết lập & Cài đặt" },
  { id: "source", label: "1. Nguồn & Tài nguyên" },
  { id: "produce", label: "2. Sản xuất video" },
  { id: "adapt", label: "3. Studio chuyển thể" },
  { id: "edit", label: "4. Dựng & Phong cách" },
  { id: "publish", label: "5. Phát hành" },
  { id: "overview", label: "Tổng quan & Trợ giúp" },
];

export default function UserGuidePage() {
  const { activeWorkspace } = useWorkspace();
  const activePolicy: ContentPolicy =
    activeWorkspace?.content_policy || "strict_footage";

  const [tab, setTab] = useState("roadmap");
  const [query, setQuery] = useState("");
  const [clusterFilter, setClusterFilter] = useState<"all" | GuideClusterId>("all");

  const searchResults = useMemo(() => searchGuideContent(query), [query]);
  const isSearching = query.trim().length > 0;

  const filteredPages = useMemo(() => {
    if (clusterFilter === "all") return ALL_PAGE_GUIDES;
    return ALL_PAGE_GUIDES.filter((p) => p.clusterId === clusterFilter);
  }, [clusterFilter]);

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      <PageHeader
        icon={<LifeBuoy className="w-5 h-5" />}
        title="Hướng Dẫn Sử Dụng Toàn Diện — Dành Cho Người Mới"
        badges={
          <>
            <PolicyBadge policy={activePolicy} showDetail />
            <Badge tone="sky">9 Studio • 5 Luồng chuẩn • 23 Trang</Badge>
          </>
        }
        description="Sổ tay cầm tay chỉ việc bằng tiếng Việt dễ hiểu: từ bước lấy khóa API đầu tiên, thứ tự trang nào làm trước - trang nào làm sau, đến cách sử dụng từng Studio và gỡ lỗi tức thì."
        actions={
          <>
            <Button asChild variant="secondary">
              <Link href="/settings?tab=keys">
                <ShieldCheck className="w-4 h-4" /> Kho Khóa API
              </Link>
            </Button>
            <Button asChild>
              <Link href="/welcome">
                <Rocket className="w-4 h-4" /> Mở Thiết lập 4 Bước
              </Link>
            </Button>
          </>
        }
      />

      {/* Search bar + Quick tip about contextual '?' drawer */}
      <Card className="space-y-3">
        <div className="relative">
          <Search className="w-4 h-4 text-[var(--text-muted)] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Tìm nhanh bất kỳ vấn đề nào: ví dụ 'lấy khóa claude', 'tách cảnh shot', 'việt hóa douyin', 'lỗi mật khẩu vcx', 'nhãn vàng'..."
            aria-label="Tìm kiếm trong hướng dẫn sử dụng"
            className="w-full rounded-[11px] border border-[var(--border-strong)] bg-[var(--bg-input)] pl-10 pr-10 py-2.5 text-[13.5px] text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none focus:border-[var(--c-solid)]"
          />
          {isSearching && (
            <button
              type="button"
              onClick={() => setQuery("")}
              aria-label="Xóa từ khóa tìm kiếm"
              className="absolute right-3 top-1/2 -translate-y-1/2 rounded-md p-1 text-[var(--text-muted)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)] cursor-pointer"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 text-[12.5px] text-[var(--text-muted)]">
          <span className="inline-flex items-center gap-1.5">
            <HelpCircle className="w-3.5 h-3.5 text-[var(--c-icon)]" />
            <span>
              <strong>Mẹo thao tác nhanh:</strong> Ở góc trên bên phải của <strong>mọi trang</strong> đều có nút{" "}
              <strong className="text-[var(--text-primary)]">&ldquo;? Hướng dẫn trang này&rdquo;</strong> mở ngăn đọc song song mà không che màn hình làm việc!
            </span>
          </span>
          <div className="flex flex-wrap gap-1.5">
            {["khóa API", "tách Shot", "Việt hóa", "nhãn vàng", "Telegram"].map((kw) => (
              <button
                key={kw}
                type="button"
                onClick={() => setQuery(kw)}
                className="rounded-full border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-0.5 text-[11.5px] font-medium text-[var(--text-secondary)] hover:border-[var(--c-bd)] hover:text-[var(--c-tx)] cursor-pointer"
              >
                #{kw}
              </button>
            ))}
          </div>
        </div>
      </Card>

      {/* Search Results Mode */}
      {isSearching ? (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <SectionHeading>
              Kết quả tìm kiếm cho &ldquo;{query}&rdquo; ({searchResults.totalMatches} mục khớp)
            </SectionHeading>
            <Button
              type="button"
              size="sm"
              variant="secondary"
              onClick={() => setQuery("")}
            >
              Quay lại chế độ phân mục
            </Button>
          </div>

          {searchResults.totalMatches === 0 && (
            <Card className="text-center py-8 space-y-2">
              <div className="text-[15px] font-bold text-[var(--text-primary)]">
                Không tìm thấy mục nào khớp với từ khóa &ldquo;{query}&rdquo;
              </div>
              <p className="text-[13px] text-[var(--text-muted)]">
                Hãy thử gõ ngắn gọn hơn như &ldquo;footage&rdquo;, &ldquo;api&rdquo;, &ldquo;duyệt&rdquo;, &ldquo;việt hóa&rdquo; hoặc &ldquo;mô hình&rdquo;.
              </p>
            </Card>
          )}

          {searchResults.workflows.length > 0 && (
            <section className="space-y-3">
              <SectionHeading>Luồng làm việc liên quan ({searchResults.workflows.length})</SectionHeading>
              <WorkflowsSection
                workflows={searchResults.workflows}
                activePolicy={activePolicy}
              />
            </section>
          )}

          {searchResults.pages.length > 0 && (
            <section className="space-y-3">
              <SectionHeading>Hướng dẫn Trang &amp; Studio ({searchResults.pages.length})</SectionHeading>
              <div className="space-y-4">
                {searchResults.pages.map((pg) => (
                  <PageGuideCard key={pg.route} guide={pg} activePolicy={activePolicy} />
                ))}
              </div>
            </section>
          )}

          {(searchResults.troubleshooting.length > 0 ||
            searchResults.fallbacks.length > 0 ||
            searchResults.glossary.length > 0) && (
            <GlossaryAndFallbacksSection
              glossary={searchResults.glossary}
              fallbacks={searchResults.fallbacks}
              cpuModels={[]}
              troubleshooting={searchResults.troubleshooting}
            />
          )}

          {searchResults.advanced.length > 0 && (
            <AdvancedGuideSection
              topics={searchResults.advanced}
              telegramCommands={[]}
            />
          )}
        </div>
      ) : (
        /* Normal 6-Tab Mode */
        <TabsRoot value={tab} onValueChange={setTab} className="space-y-5">
          <TabsBar aria-label="Các phân mục hướng dẫn sử dụng">
            <TabTrigger value="roadmap">
              <Compass className="w-3.5 h-3.5" /> 1. Lộ trình bắt đầu
            </TabTrigger>
            <TabTrigger value="workflows">
              <Workflow className="w-3.5 h-3.5" /> 2. 5 Luồng làm việc
            </TabTrigger>
            <TabTrigger value="studios">
              <Clapperboard className="w-3.5 h-3.5" /> 3. Cách dùng 9 Studio
            </TabTrigger>
            <TabTrigger value="pages">
              <BookOpen className="w-3.5 h-3.5" /> 4. Tra cứu từng trang
            </TabTrigger>
            <TabTrigger value="glossary">
              <Sparkles className="w-3.5 h-3.5" /> 5. Thuật ngữ, Nhãn vàng &amp; Gỡ lỗi
            </TabTrigger>
            <TabTrigger value="advanced">
              <Rocket className="w-3.5 h-3.5" /> 6. Nâng cao &amp; Telegram
            </TabTrigger>
          </TabsBar>

          {/* TAB 1: Getting Started Roadmap + 3 Policy Modes */}
          <TabPanel value="roadmap" className="space-y-5">
            <GettingStartedRoadmap mode="guide" />

            <Card className="space-y-3">
              <SectionHeading>
                Hiểu rõ 3 Loại Chính sách Kênh (Workspace) để không bị khóa nhầm tính năng
              </SectionHeading>
              <p className="text-[13px] text-[var(--text-secondary)]">
                Mỗi thương hiệu (Workspace) được gắn 1 trong 3 hàng rào bảo vệ nội dung. Nếu bạn muốn vừa bán hàng thật vừa xây một kênh kể truyện AI hoặc Việt hóa, hãy bấm góc trên bên trái tạo <strong>2 Workspace riêng biệt</strong>!
              </p>
              <div className="grid md:grid-cols-3 gap-3">
                {(["strict_footage", "hybrid_remix", "full_ai"] as ContentPolicy[]).map(
                  (pol) => {
                    const isCurrent = pol === activePolicy;
                    return (
                      <div
                        key={pol}
                        className={`rounded-[12px] border p-3.5 space-y-1.5 ${
                          isCurrent
                            ? "border-[var(--c-bd)] bg-[var(--c-soft)]"
                            : "border-[var(--border-subtle)] bg-[var(--bg-elevated)]"
                        }`}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <PolicyBadge policy={pol} />
                          {isCurrent && <Badge tone="emerald">Kênh đang mở</Badge>}
                        </div>
                        <div className="text-[13.5px] font-bold text-[var(--text-primary)]">
                          {POLICY_PLAIN_LABELS[pol].short}
                        </div>
                        <p className="text-[12.5px] leading-relaxed text-[var(--text-secondary)]">
                          {POLICY_PLAIN_LABELS[pol].summary}
                        </p>
                      </div>
                    );
                  }
                )}
              </div>
            </Card>
          </TabPanel>

          {/* TAB 2: 5 Goal-based Workflows */}
          <TabPanel value="workflows">
            <WorkflowsSection
              workflows={WORKFLOW_GUIDES}
              activePolicy={activePolicy}
            />
          </TabPanel>

          {/* TAB 3: All 9 Studios */}
          <TabPanel value="studios" className="space-y-4">
            <div className="rounded-[12px] border border-[var(--border-subtle)] bg-[var(--bg-card)] px-4 py-3 text-[13px] text-[var(--text-secondary)]">
              Phần mềm tích hợp <strong>9 Studio chuyên biệt</strong> (8 Studio chính thức + 1 Studio thử nghiệm). Lưu ý quan trọng: <strong>mọi video xuất xong từ cả 9 Studio đều tự động chuyển về trang Duyệt &amp; Lịch đăng (/approval)</strong> để bạn kiểm tra và tải gói đăng bài!
            </div>
            {STUDIO_PAGE_GUIDES.map((st) => (
              <PageGuideCard key={st.route} guide={st} activePolicy={activePolicy} />
            ))}
          </TabPanel>

          {/* TAB 4: Per-Page Reference (All 22 routes) */}
          <TabPanel value="pages" className="space-y-4">
            <div className="flex flex-wrap gap-1.5">
              {CLUSTER_FILTERS.map((cf) => (
                <button
                  key={cf.id}
                  type="button"
                  onClick={() => setClusterFilter(cf.id)}
                  className={`rounded-[9px] border px-3 py-1.5 text-[12.5px] font-semibold cursor-pointer transition-colors ${
                    clusterFilter === cf.id
                      ? "border-[var(--c-bd)] bg-[var(--c-soft)] text-[var(--c-tx)]"
                      : "border-[var(--border-subtle)] bg-[var(--bg-card)] text-[var(--text-secondary)] hover:border-[var(--c-bd)]"
                  }`}
                >
                  {cf.label}
                </button>
              ))}
            </div>
            <div className="space-y-4">
              {filteredPages.map((pg) => (
                <PageGuideCard key={pg.route} guide={pg} activePolicy={activePolicy} />
              ))}
            </div>
          </TabPanel>

          {/* TAB 5: Glossary, 11 Yellow Badges, 8 CPU Models & Common Errors */}
          <TabPanel value="glossary">
            <GlossaryAndFallbacksSection
              glossary={GLOSSARY_ITEMS}
              fallbacks={FALLBACK_BADGE_GUIDES}
              cpuModels={CPU_MODEL_GUIDES}
              troubleshooting={TROUBLESHOOTING_ITEMS}
            />
          </TabPanel>

          {/* TAB 6: Advanced & 16 Telegram Commands */}
          <TabPanel value="advanced">
            <AdvancedGuideSection
              topics={ADVANCED_TOPIC_GUIDES}
              telegramCommands={TELEGRAM_COMMANDS}
            />
          </TabPanel>
        </TabsRoot>
      )}
    </div>
  );
}
