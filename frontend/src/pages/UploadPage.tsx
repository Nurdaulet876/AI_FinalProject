import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";

import { useUpload } from "@/api/client";
import { Hero } from "@/components/Hero";
import { ProcessingScreen } from "@/components/ProcessingScreen";
import { useToast } from "@/components/toast";

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

export function UploadPage() {
  const [consent, setConsent] = useState(false);
  const [processing, setProcessing] = useState<string | null>(null);
  const upload = useUpload();
  const navigate = useNavigate();
  const toast = useToast();

  // Если пользователь ушёл с экрана обработки, ответ не должен его возвращать.
  const here = useRef(true);
  useEffect(() => {
    here.current = true;
    return () => {
      here.current = false;
    };
  }, []);

  const start = async (file: File) => {
    setProcessing(file.name);
    try {
      const [document] = await Promise.all([upload.mutateAsync({ file, consent }), sleep(1200)]);
      if (here.current) void navigate(`/documents/${document.id}`);
    } catch (error) {
      toast(error instanceof Error ? error.message : "Не удалось загрузить документ");
      if (here.current) setProcessing(null);
    }
  };

  return processing === null ? (
    <Hero consent={consent} onConsentChange={setConsent} onFile={start} />
  ) : (
    <ProcessingScreen name={processing} />
  );
}
