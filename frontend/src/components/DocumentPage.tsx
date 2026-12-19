import { Download } from "lucide-react";
import { useMemo, useState } from "react";

import type { DocumentDetail } from "@/api/client";
import { DocumentViewer, type Highlight } from "@/components/DocumentViewer";
import { PrivacyNotice } from "@/components/PrivacyNotice";
import { RiskSummary } from "@/components/RiskSummary";
import { ChatTab } from "@/components/tabs/ChatTab";
import { OverviewTab } from "@/components/tabs/OverviewTab";
import { QualityTab } from "@/components/tabs/QualityTab";
import { RisksTab } from "@/components/tabs/RisksTab";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { SAMPLE_NAME } from "@/lib/sample";
import { loadSecrets } from "@/lib/unmask";

type Props = { document: DocumentDetail; deleting: boolean; onDelete: () => void };

/** Скачивается обезличенная версия: реальные значения не должны попадать в файл. */
function download({ clauses, analysis }: DocumentDetail) {
  const blob = new Blob([JSON.stringify({ clauses, analysis }, null, 2)], { type: "application/json" });
  const link = window.document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = "analysis.json";
  link.click();
  URL.revokeObjectURL(link.href);
}

export function DocumentPage({ document, deleting, onDelete }: Props) {
  const secrets = useMemo(() => loadSecrets(document.id), [document.id]);
  const mapping = secrets?.mapping ?? {};
  const { analysis, clauses } = document;
  const [tab, setTab] = useState("overview");
  const [highlight, setHighlight] = useState<Highlight | null>(null);
  const risky = useMemo(() => new Set(analysis.risks.map((r) => r.clause_id)), [analysis]);
  const jump = (clauseId: string, quote: string) =>
    setHighlight((previous) => ({ clauseId, quote, nonce: (previous?.nonce ?? 0) + 1 }));

  return (
    <div className="pt-6 pb-10">
      <RiskSummary document={document} name={secrets?.name ?? document.name} />
      <PrivacyNotice expiresAt={document.expires_at} hasMapping={secrets !== null} deleting={deleting} onDelete={onDelete} />
      <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)] items-start gap-4 max-[980px]:grid-cols-1">
        <DocumentViewer clauses={clauses} risky={risky} mapping={mapping} highlight={highlight} />
        <Tabs value={tab} onValueChange={setTab} className="min-w-0 gap-0 overflow-hidden rounded-[20px] border bg-surface shadow-glow">
          <div className="flex flex-wrap items-center gap-2.5 border-b px-4 py-2.5">
            <TabsList className="bg-bg2">
              <TabsTrigger value="overview">Обзор</TabsTrigger>
              <TabsTrigger value="risks">
                Риски <span className="rounded-full bg-bad-bg px-1.5 text-[10.5px] text-bad">{analysis.risks.length}</span>
              </TabsTrigger>
              <TabsTrigger value="chat">Чат</TabsTrigger>
              <TabsTrigger value="quality">Качество</TabsTrigger>
            </TabsList>
            {tab === "overview" && (
              <Button variant="outline" size="sm" className="ml-auto" onClick={() => download(document)}>
                <Download /> JSON
              </Button>
            )}
          </div>
          <div className="max-h-[calc(100vh-330px)] min-h-[420px] overflow-auto px-4 pt-4 pb-5 max-[980px]:max-h-none">
            <TabsContent value="overview">
              <OverviewTab analysis={analysis} mapping={mapping} onJump={jump} />
            </TabsContent>
            <TabsContent value="risks">
              <RisksTab risks={analysis.risks} mapping={mapping} onJump={jump} />
            </TabsContent>
            {/* Не размонтируется: ожидающий вопрос не теряется при переключении вкладок. */}
            <TabsContent value="chat" forceMount className="data-[state=inactive]:hidden">
              <ChatTab documentId={document.id} mapping={mapping} sample={secrets?.name === SAMPLE_NAME} onJump={jump} />
            </TabsContent>
            <TabsContent value="quality">
              <QualityTab />
            </TabsContent>
          </div>
        </Tabs>
      </div>
    </div>
  );
}
